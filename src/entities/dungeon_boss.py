"""The Ashen Titan: a telegraphed, two-phase dungeon boss."""

import math

import pygame


class DungeonBoss:
    """A heavy guardian with dodgeable slams and a phase-two shockwave."""

    NAME = "THE ASHEN TITAN"
    MAX_HEALTH = 780
    XP_REWARD = 150

    # The 128x128 source drawing has a ground line at y=118. Crop to the
    # grounded artwork, then scale it to a readable 80x74 visual size.
    # The 48x48 collision rectangle remains the physical footprint.
    SPRITE_SOURCE_WIDTH = 128
    SPRITE_SOURCE_GROUND_Y = 118
    SPRITE_RENDER_WIDTH = 80
    SPRITE_RENDER_HEIGHT = 74

    SLAM_RANGE = 118
    SLAM_RADIUS = 74
    SLAM_DAMAGE = 28
    SLAM_WINDUP = 0.82
    SLAM_COOLDOWN = 1.55

    PULSE_TRIGGER_RANGE = 258
    PULSE_RADIUS = 178
    PULSE_DAMAGE = 23
    PULSE_WINDUP = 1.15
    PULSE_COOLDOWN = 6.2

    # Berserker Charge: a committed, dodgeable rush with wall-safe substeps.
    CHARGE_MIN_RANGE = 170
    # Absolute ceiling: 223.6px travel plus the maximum diagonal contact
    # allowance for the 48x48 boss and 40x40 player hitboxes. The exact
    # directional limit is calculated before each charge.
    CHARGE_TRIGGER_RANGE = 286
    CHARGE_DAMAGE = 34
    CHARGE_SPEED = 430
    CHARGE_WINDUP = 0.68
    CHARGE_DURATION = 0.52
    CHARGE_COOLDOWN = 6.8
    CHARGE_RECOVERY = 0.82

    def __init__(self, x, y):
        self.rect = pygame.Rect(int(x), int(y), 48, 48)
        self.max_health = self.MAX_HEALTH
        self.health = self.max_health
        self.xp_reward = self.XP_REWARD

        self.speed = 92
        self.phase_two_speed = 126

        self.state = "approach"
        self.state_timer = 0.0
        self.attack_cooldown = 0.0
        self.special_cooldown = 4.5
        self.charge_cooldown = 2.5
        self.facing_direction = "up"
        self.charge_direction = (0.0, -1.0)
        self.telegraph_position = None
        self.hit_flash_timer = 0.0

        # Presentation-only state. Fractional movement remainder keeps the
        # existing integer Rect/tile-navigation model frame-rate independent.
        self.animation_time = 0.0
        self.moving = False
        self.slam_animation_timer = 0.0
        self._move_remainder_x = 0.0
        self._move_remainder_y = 0.0
        self._move_direction_x = 0
        self._move_direction_y = 0

        self.path = []
        self.path_goal = None
        self.path_refresh_timer = 0.0

        self.title_font = pygame.font.Font(None, 25)
        self.health_font = pygame.font.Font(None, 20)

    @property
    def is_phase_two(self):
        return self.health <= self.max_health * 0.5 and not self.is_dead()

    @property
    def is_telegraphing(self):
        return self.state in ("slam_windup", "pulse_windup", "charge_windup")

    def is_dead(self):
        return self.health <= 0

    def take_damage(self, damage):
        """Apply damage and preserve the boss's health bounds."""
        if self.is_dead():
            return
        self.health = max(0, self.health - max(0, int(damage)))
        self.hit_flash_timer = 0.12

    def update(self, player, dt, world):
        """Advance boss AI, including warning periods before every attack."""
        if self.is_dead():
            return

        dt = max(0.0, float(dt))
        self.animation_time += dt
        self.moving = False
        self.slam_animation_timer = max(0.0, self.slam_animation_timer - dt)
        self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        self.charge_cooldown = max(0.0, self.charge_cooldown - dt)

        dx = player.rect.centerx - self.rect.centerx
        dy = player.rect.centery - self.rect.centery
        distance = math.hypot(dx, dy)

        # Keep the artwork facing the player during approach and recovery.
        # During a charge, the direction is locked at the end of the wind-up.
        if self.state not in ("charge_windup", "charging"):
            self._update_facing(dx, dy)

        if self.state == "slam_windup":
            self.state_timer = max(0.0, self.state_timer - dt)
            if self.state_timer <= 0.0:
                self._resolve_slam(player)
            return

        if self.state == "pulse_windup":
            self.state_timer = max(0.0, self.state_timer - dt)
            if self.state_timer <= 0.0:
                self._resolve_pulse(player)
            return

        if self.state == "charge_windup":
            self.state_timer = max(0.0, self.state_timer - dt)
            if self.state_timer <= 0.0:
                self.state = "charging"
                self.state_timer = self.CHARGE_DURATION
                self.telegraph_position = None
            return

        if self.state == "charging":
            self._advance_charge(player, dt, world)
            return

        if self.state == "recover":
            self.state_timer = max(0.0, self.state_timer - dt)
            if self.state_timer <= 0.0:
                self.state = "approach"
            return

        if self.is_phase_two:
            self.special_cooldown = max(0.0, self.special_cooldown - dt)
            if (
                self.special_cooldown <= 0.0
                and distance <= self.PULSE_TRIGGER_RANGE
            ):
                self.state = "pulse_windup"
                self.state_timer = self.PULSE_WINDUP
                self.telegraph_position = self.rect.center
                self.special_cooldown = self.PULSE_COOLDOWN
                return

        if distance <= self.SLAM_RANGE and self.attack_cooldown <= 0.0:
            self.state = "slam_windup"
            self.state_timer = self.SLAM_WINDUP
            # Lock the target on telegraph start. Movement after this moment
            # lets a player evade the impact instead of tracking unfairly.
            self.telegraph_position = player.rect.center
            self.attack_cooldown = (
                self.SLAM_COOLDOWN * (0.78 if self.is_phase_two else 1.0)
            )
            return

        charge_direction = (
            (dx / distance, dy / distance) if distance > 0.0 else (0.0, 0.0)
        )
        if (
            self.charge_cooldown <= 0.0
            and self.CHARGE_MIN_RANGE <= distance <= self.CHARGE_TRIGGER_RANGE
            and self._can_charge_target(
                player, world, charge_direction, distance
            )
        ):
            # Lock the player's current position. Dodging during the warning
            # can therefore make the charge miss instead of homing unfairly.
            self.charge_direction = charge_direction
            self._update_facing(dx, dy)
            self.state = "charge_windup"
            self.state_timer = self.CHARGE_WINDUP
            self.telegraph_position = player.rect.center
            self.charge_cooldown = (
                self.CHARGE_COOLDOWN * (0.86 if self.is_phase_two else 1.0)
            )
            return

        self._move_toward(player, dt, world)

    def _can_charge_target(self, player, world, direction, distance):
        """Check that the target is reachable and the full charge lane is clear."""
        half_width = (self.rect.width + player.rect.width) / 2.0
        half_height = (self.rect.height + player.rect.height) / 2.0

        # For a locked straight-line direction, determine how much centre
        # separation remains when the two axis-aligned hitboxes first touch.
        contact_limits = []
        if abs(direction[0]) > 1e-9:
            contact_limits.append(half_width / abs(direction[0]))
        if abs(direction[1]) > 1e-9:
            contact_limits.append(half_height / abs(direction[1]))

        if not contact_limits:
            return False

        contact_margin = min(contact_limits)
        maximum_reach = (
            self.CHARGE_SPEED * self.CHARGE_DURATION + contact_margin
        )
        if distance > min(self.CHARGE_TRIGGER_RANGE, maximum_reach):
            return False

        return self._has_clear_charge_lane(player, world, direction)

    def _has_clear_charge_lane(self, player, world, direction):
        """Simulate the charge's swept hitbox without changing the boss state."""
        total_distance = self.CHARGE_SPEED * self.CHARGE_DURATION
        steps = max(1, int(math.ceil(total_distance / 3.0)))
        step_dx = direction[0] * total_distance / steps
        step_dy = direction[1] * total_distance / steps
        accumulated_x = 0.0
        accumulated_y = 0.0
        applied_x = 0
        applied_y = 0

        for _ in range(steps):
            accumulated_x += step_dx
            accumulated_y += step_dy
            next_x = int(round(accumulated_x))
            next_y = int(round(accumulated_y))
            move_x = next_x - applied_x
            move_y = next_y - applied_y
            applied_x = next_x
            applied_y = next_y

            if move_x == 0 and move_y == 0:
                continue

            candidate = self.rect.copy()
            candidate.x += next_x
            candidate.y += next_y

            # Use cumulative offsets so this preflight follows the exact swept
            # path rather than testing every step beside the starting position.
            # A wall before the target makes this an invalid charge lane.
            if world.collides_with_wall(candidate):
                return False

            if candidate.colliderect(player.rect):
                return True

        return False

    def _resolve_slam(self, player):
        target = self.telegraph_position
        if target is not None:
            distance = math.hypot(
                player.rect.centerx - target[0],
                player.rect.centery - target[1],
            )
            if distance <= self.SLAM_RADIUS:
                player.take_damage(
                    self.SLAM_DAMAGE + (4 if self.is_phase_two else 0)
                )
        self.state = "recover"
        self.state_timer = 0.68
        self.slam_animation_timer = 0.34
        self.telegraph_position = None

    def _resolve_pulse(self, player):
        center = self.telegraph_position or self.rect.center
        distance = math.hypot(
            player.rect.centerx - center[0],
            player.rect.centery - center[1],
        )
        if distance <= self.PULSE_RADIUS:
            player.take_damage(self.PULSE_DAMAGE)
        self.state = "recover"
        self.state_timer = 0.82
        self.telegraph_position = None

    def _update_facing(self, dx, dy):
        '''Face the strongest cardinal component of the target direction.'''
        if abs(dx) >= abs(dy) and abs(dx) > 0:
            self.facing_direction = "right" if dx > 0 else "left"
        elif abs(dy) > 0:
            self.facing_direction = "down" if dy > 0 else "up"

    def _finish_charge(self):
        '''End a charge on impact, wall contact, or timeout.'''
        self.state = "recover"
        self.state_timer = self.CHARGE_RECOVERY
        self.telegraph_position = None
        self.path = []
        self.path_refresh_timer = 0.0
        self._move_remainder_x = 0.0
        self._move_remainder_y = 0.0
        self._move_direction_x = 0
        self._move_direction_y = 0

    def _advance_charge(self, player, dt, world):
        '''Move along the locked direction in short collision-safe steps.'''
        active_time = min(max(0.0, dt), self.state_timer)
        if active_time <= 0.0:
            self._finish_charge()
            return

        distance = self.CHARGE_SPEED * active_time
        steps = max(1, int(math.ceil(distance / 3.0)))
        step_dx = self.charge_direction[0] * distance / steps
        step_dy = self.charge_direction[1] * distance / steps
        accumulated_x = 0.0
        accumulated_y = 0.0
        applied_x = 0
        applied_y = 0

        for _ in range(steps):
            accumulated_x += step_dx
            accumulated_y += step_dy
            next_x = int(round(accumulated_x))
            next_y = int(round(accumulated_y))
            move_x = next_x - applied_x
            move_y = next_y - applied_y
            applied_x = next_x
            applied_y = next_y

            if move_x == 0 and move_y == 0:
                continue

            candidate = self.rect.copy()
            candidate.x += move_x
            candidate.y += move_y

            # Three-pixel maximum steps prevent the fast charge tunnelling
            # through a thin wall between frames.
            if world.collides_with_wall(candidate):
                self._finish_charge()
                return

            if candidate.colliderect(player.rect):
                player.take_damage(self.CHARGE_DAMAGE)
                self._finish_charge()
                return

            self.rect = candidate
            self.moving = True

        self.state_timer = max(0.0, self.state_timer - active_time)
        if self.state_timer <= 0.0:
            self._finish_charge()

    def _find_clearance_path(self, current_tile, goal_tile, player, world):
        """Find a route whose every waypoint fits the boss's full hitbox."""
        # Keep simple/custom worlds compatible with existing isolated tests.
        if not all(
            hasattr(world, name)
            for name in ("columns", "rows", "get_width", "get_height")
        ):
            route = world.find_path(current_tile, goal_tile)
            return route[1:] if len(route) > 1 else []

        from collections import deque

        tile_size = world.TILE_SIZE
        map_width = world.get_width()
        map_height = world.get_height()
        safe_cache = {}

        def can_occupy(tile):
            """Check the complete boss rectangle at a tile-aligned position."""
            if tile in safe_cache:
                return safe_cache[tile]

            column, row = tile
            x = column * tile_size
            y = row * tile_size

            if (
                column < 0 or column >= world.columns
                or row < 0 or row >= world.rows
                or x + self.rect.width > map_width
                or y + self.rect.height > map_height
            ):
                safe_cache[tile] = False
                return False

            candidate = pygame.Rect(
                x, y, self.rect.width, self.rect.height
            )
            safe_cache[tile] = not world.collides_with_wall(candidate)
            return safe_cache[tile]

        # Ordinarily the boss is tile-aligned. If it was interrupted between
        # tiles, select a nearby safe alignment point to recover its route.
        start = current_tile
        if not can_occupy(start):
            nearby = []
            for row in range(max(0, current_tile[1] - 3),
                             min(world.rows, current_tile[1] + 4)):
                for column in range(max(0, current_tile[0] - 3),
                                   min(world.columns, current_tile[0] + 4)):
                    candidate = (column, row)
                    if can_occupy(candidate):
                        nearby.append(candidate)

            if not nearby:
                return []

            start = min(
                nearby,
                key=lambda tile: (
                    (tile[0] * tile_size - self.rect.x) ** 2
                    + (tile[1] * tile_size - self.rect.y) ** 2
                ),
            )

        # Search only positions where the complete 48x48 hitbox fits.
        frontier = deque([start])
        previous = {start: None}
        directions = ((1, 0), (-1, 0), (0, 1), (0, -1))
        target = None

        while frontier:
            current = frontier.popleft()

            if current == goal_tile:
                target = current
                break

            for dx, dy in directions:
                neighbour = (current[0] + dx, current[1] + dy)

                if neighbour in previous or not can_occupy(neighbour):
                    continue

                previous[neighbour] = current
                frontier.append(neighbour)

        # If the player's tile cannot accommodate the boss or isn't reachable
        # with its hitbox, approach the closest reachable safe position.
        if target is None:
            target = min(
                previous,
                key=lambda tile: (
                    (tile[0] * tile_size + self.rect.width / 2
                     - player.rect.centerx) ** 2
                    + (tile[1] * tile_size + self.rect.height / 2
                       - player.rect.centery) ** 2
                ),
            )

        route = []
        node = target
        while node is not None:
            route.append(node)
            node = previous[node]
        route.reverse()

        already_aligned = (
            self.rect.x == current_tile[0] * tile_size
            and self.rect.y == current_tile[1] * tile_size
        )

        # An aligned source is already occupied; don't target it again.
        # Otherwise, include the safe alignment point as the first waypoint.
        if start == current_tile and already_aligned:
            return route[1:]
        return route

    def _move_toward(self, player, dt, world):
        """Follow floor paths with smooth, frame-rate-independent movement."""
        tile_size = world.TILE_SIZE
        current_tile = (
            self.rect.x // tile_size,
            self.rect.y // tile_size,
        )
        goal_tile = (
            player.rect.x // tile_size,
            player.rect.y // tile_size,
        )
        aligned = (
            self.rect.x % tile_size == 0
            and self.rect.y % tile_size == 0
        )
        self.path_refresh_timer = max(0.0, self.path_refresh_timer - dt)

        should_refresh_path = (
            self.path_refresh_timer <= 0.0
            or goal_tile != self.path_goal
        )
        # If collision clears the route between tile boundaries, allow a
        # fresh path calculation instead of waiting for perfect alignment.
        if should_refresh_path and (aligned or not self.path):
            self.path = self._find_clearance_path(
                current_tile, goal_tile, player, world
            )
            self.path_goal = goal_tile
            self.path_refresh_timer = 0.45

        if not self.path:
            self._move_remainder_x = 0.0
            self._move_remainder_y = 0.0
            self._move_direction_x = 0
            self._move_direction_y = 0
            return

        target_column, target_row = self.path[0]
        target_x = target_column * tile_size
        target_y = target_row * tile_size
        dx = target_x - self.rect.x
        dy = target_y - self.rect.y

        if abs(dx) <= 1 and abs(dy) <= 1:
            moved = self.rect.x != target_x or self.rect.y != target_y
            self.rect.x = target_x
            self.rect.y = target_y
            self.path.pop(0)
            self.moving = self.moving or moved
            if not self.path:
                self._move_remainder_x = 0.0
                self._move_remainder_y = 0.0
                self._move_direction_x = 0
                self._move_direction_y = 0
                return
            target_column, target_row = self.path[0]
            target_x = target_column * tile_size
            target_y = target_row * tile_size
            dx = target_x - self.rect.x
            dy = target_y - self.rect.y

        move_speed = self.phase_two_speed if self.is_phase_two else self.speed
        # Clearance recovery can begin between tile centres. Normalize the
        # rare diagonal alignment step so its total speed is not exaggerated.
        axis_speed = (
            move_speed / math.sqrt(2.0) if dx and dy else move_speed
        )

        direction_x = 1 if dx > 0 else (-1 if dx < 0 else 0)
        if direction_x != self._move_direction_x:
            self._move_remainder_x = 0.0
            self._move_direction_x = direction_x
        if direction_x == 0:
            self._move_remainder_x = 0.0
        else:
            budget_x = axis_speed * dt + self._move_remainder_x
            amount_x = min(abs(dx), int(budget_x))
            # Keep unused distance across a waypoint when the next segment
            # continues in the same direction; a turn resets it below.
            self._move_remainder_x = max(0.0, budget_x - amount_x)
            if amount_x:
                candidate = self.rect.copy()
                candidate.x += direction_x * amount_x
                if not world.collides_with_wall(candidate):
                    self.rect.x = candidate.x
                    self.moving = True
                else:
                    self.path = []
                    self.path_refresh_timer = 0.0
                    self._move_remainder_x = 0.0
                    self._move_remainder_y = 0.0
                    self._move_direction_x = 0
                    self._move_direction_y = 0
                    return

        direction_y = 1 if dy > 0 else (-1 if dy < 0 else 0)
        if direction_y != self._move_direction_y:
            self._move_remainder_y = 0.0
            self._move_direction_y = direction_y
        if direction_y == 0:
            self._move_remainder_y = 0.0
        else:
            budget_y = axis_speed * dt + self._move_remainder_y
            amount_y = min(abs(dy), int(budget_y))
            self._move_remainder_y = max(0.0, budget_y - amount_y)
            if amount_y:
                candidate = self.rect.copy()
                candidate.y += direction_y * amount_y
                if not world.collides_with_wall(candidate):
                    self.rect.y = candidate.y
                    self.moving = True
                else:
                    self.path = []
                    self.path_refresh_timer = 0.0
                    self._move_remainder_x = 0.0
                    self._move_remainder_y = 0.0
                    self._move_direction_x = 0
                    self._move_direction_y = 0
                    return

    def render(self, screen, camera):
        """Draw the Ashen Titan as an animated, ember-marked hammer warrior."""
        if self.is_dead():
            return

        rect = camera.apply(self.rect)
        sprite = pygame.Surface(
            (self.SPRITE_SOURCE_WIDTH, self.SPRITE_SOURCE_WIDTH),
            pygame.SRCALPHA,
        )
        cx = self.SPRITE_SOURCE_WIDTH // 2

        # Warm skin, dark leather, weathered bronze, and volcanic steel.
        outline = (24, 13, 14)
        skin_shadow = (73, 34, 31)
        skin = (137, 65, 47)
        skin_light = (190, 103, 72)
        skin_highlight = (220, 139, 93)
        leather = (57, 30, 29)
        leather_light = (105, 52, 39)
        bronze = (151, 91, 49)
        bronze_light = (211, 151, 82)
        iron = (54, 56, 60)
        iron_light = (111, 111, 105)
        ember = (255, 91, 43) if self.is_phase_two else (224, 112, 48)
        ember_light = (255, 190, 105)

        breath = int(round(math.sin(self.animation_time * 3.0) * 1.2))
        stride = 0
        if self.moving and self.state == "approach":
            stride = int(round(math.sin(self.animation_time * 10.5) * 4.0))
        elif self.state == "charging":
            stride = int(round(math.sin(self.animation_time * 17.0) * 2.0))

        # The hammer rises during its warning and settles after the impact.
        hammer_raise = 0.0
        if self.state == "slam_windup":
            hammer_raise = 1.0 - max(
                0.0, min(1.0, self.state_timer / self.SLAM_WINDUP)
            )
        elif self.slam_animation_timer > 0.0:
            hammer_raise = -0.18 * min(1.0, self.slam_animation_timer / 0.34)
        hammer_dx = int(round(-12 * hammer_raise))
        hammer_dy = int(round(-18 * hammer_raise))

        body_bob = breath
        if self.state == "charging":
            body_bob += 3

        # Ground shadow and a faint phase-two heat halo.
        pygame.draw.ellipse(
            sprite, (12, 8, 9, 175), pygame.Rect(28, 101, 72, 17)
        )
        if self.is_phase_two:
            pygame.draw.ellipse(
                sprite, (135, 43, 24, 42), pygame.Rect(27, 26, 74, 78), 3
            )

        # Legs: heavy leather trousers, greaves, and broad iron boots.
        left_leg = [
            (43, 69 + body_bob),
            (61, 71 + body_bob),
            (59 + stride, 98 + body_bob),
            (42 + stride, 98 + body_bob),
        ]
        right_leg = [
            (66, 71 + body_bob),
            (84, 68 + body_bob),
            (87 - stride, 98 + body_bob),
            (70 - stride, 98 + body_bob),
        ]
        pygame.draw.polygon(sprite, outline, left_leg)
        pygame.draw.polygon(sprite, leather, [
            (46, 73 + body_bob), (58, 74 + body_bob),
            (56 + stride, 95 + body_bob), (45 + stride, 95 + body_bob),
        ])
        pygame.draw.polygon(sprite, outline, right_leg)
        pygame.draw.polygon(sprite, leather_light, [
            (69, 74 + body_bob), (81, 72 + body_bob),
            (83 - stride, 95 + body_bob), (72 - stride, 95 + body_bob),
        ])
        pygame.draw.rect(
            sprite, outline, pygame.Rect(39 + stride, 94 + body_bob, 21, 12)
        )
        pygame.draw.rect(
            sprite, iron, pygame.Rect(42 + stride, 96 + body_bob, 15, 7)
        )
        pygame.draw.line(
            sprite, iron_light, (44 + stride, 98 + body_bob),
            (54 + stride, 98 + body_bob), 2
        )
        pygame.draw.rect(
            sprite, outline, pygame.Rect(69 - stride, 94 + body_bob, 21, 12)
        )
        pygame.draw.rect(
            sprite, iron, pygame.Rect(72 - stride, 96 + body_bob, 15, 7)
        )
        pygame.draw.line(
            sprite, iron_light, (74 - stride, 98 + body_bob),
            (84 - stride, 98 + body_bob), 2
        )

        # Broad, muscular torso with a dark outline and warm red-brown skin.
        torso_outline = [
            (35, 39 + body_bob), (43, 29 + body_bob),
            (55, 25 + body_bob), (73, 25 + body_bob),
            (87, 30 + body_bob), (96, 42 + body_bob),
            (91, 66 + body_bob), (80, 77 + body_bob),
            (48, 77 + body_bob), (37, 66 + body_bob),
        ]
        torso = [
            (39, 40 + body_bob), (46, 33 + body_bob),
            (56, 29 + body_bob), (72, 29 + body_bob),
            (84, 34 + body_bob), (91, 43 + body_bob),
            (87, 64 + body_bob), (77, 73 + body_bob),
            (51, 73 + body_bob), (42, 64 + body_bob),
        ]
        pygame.draw.polygon(sprite, outline, torso_outline)
        pygame.draw.polygon(sprite, skin_shadow, torso)
        pygame.draw.polygon(sprite, skin, [
            (43, 41 + body_bob), (50, 34 + body_bob),
            (60, 32 + body_bob), (57, 50 + body_bob),
            (50, 58 + body_bob), (43, 60 + body_bob),
        ])
        pygame.draw.polygon(sprite, skin_light, [
            (61, 32 + body_bob), (73, 32 + body_bob),
            (83, 37 + body_bob), (87, 45 + body_bob),
            (79, 55 + body_bob), (68, 50 + body_bob),
        ])
        pygame.draw.line(
            sprite, skin_highlight, (46, 42 + body_bob),
            (55, 39 + body_bob), 2
        )
        pygame.draw.line(
            sprite, skin_shadow, (50, 55 + body_bob),
            (61, 60 + body_bob), 2
        )
        pygame.draw.line(
            sprite, skin_shadow, (77, 55 + body_bob),
            (67, 60 + body_bob), 2
        )

        # Defined abdomen and a diagonal leather-and-bronze war harness.
        pygame.draw.polygon(sprite, skin, [
            (54, 57 + body_bob), (63, 59 + body_bob),
            (73, 56 + body_bob), (78, 69 + body_bob),
            (68, 74 + body_bob), (55, 71 + body_bob),
        ])
        for line_y in (62, 67):
            pygame.draw.line(
                sprite, skin_shadow,
                (59, line_y + body_bob), (70, line_y + body_bob), 2
            )
        pygame.draw.polygon(sprite, outline, [
            (43, 34 + body_bob), (48, 30 + body_bob),
            (78, 65 + body_bob), (73, 70 + body_bob),
        ])
        pygame.draw.polygon(sprite, leather_light, [
            (45, 35 + body_bob), (48, 33 + body_bob),
            (76, 64 + body_bob), (73, 67 + body_bob),
        ])
        pygame.draw.line(
            sprite, bronze_light, (49, 39 + body_bob),
            (72, 63 + body_bob), 2
        )
        pygame.draw.rect(
            sprite, outline, pygame.Rect(45, 73 + body_bob, 39, 10)
        )
        pygame.draw.rect(
            sprite, leather, pygame.Rect(48, 75 + body_bob, 33, 6)
        )
        pygame.draw.rect(
            sprite, bronze, pygame.Rect(61, 74 + body_bob, 9, 8)
        )
        pygame.draw.rect(
            sprite, bronze_light, pygame.Rect(63, 75 + body_bob, 4, 2)
        )

        # Thick, exposed upper arms make the warrior's build read clearly.
        pygame.draw.polygon(sprite, outline, [
            (34, 39 + body_bob), (43, 41 + body_bob),
            (44, 55 + body_bob), (37, 68 + body_bob),
            (27, 64 + body_bob), (28, 51 + body_bob),
        ])
        pygame.draw.polygon(sprite, skin_shadow, [
            (35, 43 + body_bob), (41, 44 + body_bob),
            (40, 55 + body_bob), (35, 64 + body_bob),
            (30, 61 + body_bob), (31, 51 + body_bob),
        ])
        pygame.draw.line(
            sprite, skin_light, (34, 48 + body_bob),
            (39, 49 + body_bob), 3
        )
        pygame.draw.polygon(sprite, outline, [
            (27, 60 + body_bob), (37, 63 + body_bob),
            (34, 76 + body_bob), (25, 75 + body_bob),
            (22, 68 + body_bob),
        ])
        pygame.draw.polygon(sprite, leather_light, [
            (27, 64 + body_bob), (34, 66 + body_bob),
            (32, 73 + body_bob), (26, 72 + body_bob),
        ])
        pygame.draw.line(
            sprite, bronze_light, (25, 68 + body_bob),
            (34, 70 + body_bob), 2
        )
        pygame.draw.polygon(sprite, outline, [
            (84, 40 + body_bob), (94, 40 + body_bob),
            (98, 53 + body_bob), (94, 66 + body_bob),
            (85, 65 + body_bob), (80, 53 + body_bob),
        ])
        pygame.draw.polygon(sprite, skin, [
            (86, 44 + body_bob), (92, 44 + body_bob),
            (94, 54 + body_bob), (91, 61 + body_bob),
            (86, 60 + body_bob), (83, 52 + body_bob),
        ])
        pygame.draw.line(
            sprite, skin_highlight, (87, 48 + body_bob),
            (92, 50 + body_bob), 2
        )

        # Shoulder guards and thick forearms give the silhouette weight.
        pygame.draw.polygon(sprite, outline, [
            (31, 35 + body_bob), (39, 27 + body_bob),
            (51, 31 + body_bob), (53, 43 + body_bob),
            (45, 52 + body_bob), (34, 47 + body_bob),
        ])
        pygame.draw.polygon(sprite, leather_light, [
            (34, 36 + body_bob), (40, 31 + body_bob),
            (48, 34 + body_bob), (49, 42 + body_bob),
            (43, 48 + body_bob), (36, 44 + body_bob),
        ])
        pygame.draw.line(
            sprite, bronze_light, (36, 36 + body_bob),
            (45, 34 + body_bob), 2
        )
        pygame.draw.polygon(sprite, outline, [
            (79, 31 + body_bob), (91, 29 + body_bob),
            (99, 39 + body_bob), (96, 51 + body_bob),
            (86, 54 + body_bob), (77, 45 + body_bob),
        ])
        pygame.draw.polygon(sprite, iron, [
            (82, 34 + body_bob), (90, 33 + body_bob),
            (95, 40 + body_bob), (93, 47 + body_bob),
            (86, 49 + body_bob), (81, 43 + body_bob),
        ])
        pygame.draw.line(
            sprite, iron_light, (84, 36 + body_bob),
            (92, 39 + body_bob), 2
        )

        # Neck, head, close-cropped dark hair, beard, and glowing eyes.
        pygame.draw.rect(
            sprite, outline, pygame.Rect(55, 17 + body_bob, 18, 17)
        )
        pygame.draw.rect(
            sprite, skin_shadow, pygame.Rect(58, 18 + body_bob, 12, 15)
        )
        pygame.draw.polygon(sprite, outline, [
            (47, 13 + body_bob), (54, 7 + body_bob),
            (74, 7 + body_bob), (81, 15 + body_bob),
            (78, 31 + body_bob), (70, 38 + body_bob),
            (54, 35 + body_bob), (48, 27 + body_bob),
        ])
        pygame.draw.polygon(sprite, skin, [
            (50, 14 + body_bob), (56, 10 + body_bob),
            (73, 10 + body_bob), (78, 16 + body_bob),
            (75, 27 + body_bob), (68, 33 + body_bob),
            (56, 31 + body_bob), (51, 25 + body_bob),
        ])
        pygame.draw.polygon(sprite, skin_light, [
            (54, 13 + body_bob), (61, 11 + body_bob),
            (73, 13 + body_bob), (69, 19 + body_bob),
            (58, 19 + body_bob),
        ])
        pygame.draw.polygon(sprite, leather, [
            (48, 16 + body_bob), (51, 8 + body_bob),
            (59, 5 + body_bob), (74, 7 + body_bob),
            (81, 15 + body_bob), (74, 13 + body_bob),
            (65, 15 + body_bob), (55, 13 + body_bob),
        ])
        pygame.draw.polygon(sprite, outline, [
            (50, 22 + body_bob), (57, 24 + body_bob),
            (64, 27 + body_bob), (73, 23 + body_bob),
            (78, 22 + body_bob), (74, 33 + body_bob),
            (65, 39 + body_bob), (55, 35 + body_bob),
        ])
        pygame.draw.line(
            sprite, ember_light, (53, 22 + body_bob),
            (59, 23 + body_bob), 2
        )
        pygame.draw.line(
            sprite, ember_light, (69, 23 + body_bob),
            (75, 22 + body_bob), 2
        )
        pygame.draw.line(
            sprite, outline, (63, 23 + body_bob),
            (61, 29 + body_bob), 2
        )
        pygame.draw.line(
            sprite, skin_highlight, (61, 29 + body_bob),
            (67, 30 + body_bob), 1
        )

        # A glowing scar/rune runs across the chest; it intensifies in phase two.
        rune_color = ember_light if self.is_phase_two else ember
        pygame.draw.line(
            sprite, rune_color, (57, 43 + body_bob),
            (65, 49 + body_bob), 2
        )
        pygame.draw.line(
            sprite, rune_color, (65, 49 + body_bob),
            (72, 44 + body_bob), 2
        )
        pygame.draw.circle(
            sprite, ember, (65, 50 + body_bob),
            3 if self.is_phase_two else 2
        )

        # The oversized maul is drawn last so it reads clearly in front of
        # the warrior. Its head has chipped iron plates and glowing fissures.
        handle_top = (87 + hammer_dx, 43 + hammer_dy + body_bob)
        handle_bottom = (103, 101 + body_bob)
        pygame.draw.line(
            sprite, outline, handle_top, handle_bottom, 11
        )
        pygame.draw.line(
            sprite, (105, 66, 43), handle_top, handle_bottom, 6
        )
        pygame.draw.line(
            sprite, bronze, (91 + hammer_dx, 61 + hammer_dy + body_bob),
            (94, 65 + body_bob), 2
        )
        pygame.draw.line(
            sprite, leather, (94, 69 + body_bob), (98, 72 + body_bob), 4
        )
        pygame.draw.line(
            sprite, bronze_light, (93, 68 + body_bob), (98, 72 + body_bob), 1
        )
        hammer_head = [
            (70 + hammer_dx, 25 + hammer_dy + body_bob),
            (101 + hammer_dx, 23 + hammer_dy + body_bob),
            (112 + hammer_dx, 34 + hammer_dy + body_bob),
            (108 + hammer_dx, 51 + hammer_dy + body_bob),
            (77 + hammer_dx, 53 + hammer_dy + body_bob),
            (66 + hammer_dx, 42 + hammer_dy + body_bob),
        ]
        pygame.draw.polygon(sprite, outline, hammer_head)
        pygame.draw.polygon(sprite, iron, [
            (73 + hammer_dx, 29 + hammer_dy + body_bob),
            (99 + hammer_dx, 27 + hammer_dy + body_bob),
            (107 + hammer_dx, 35 + hammer_dy + body_bob),
            (104 + hammer_dx, 47 + hammer_dy + body_bob),
            (79 + hammer_dx, 49 + hammer_dy + body_bob),
            (71 + hammer_dx, 41 + hammer_dy + body_bob),
        ])
        pygame.draw.line(
            sprite, iron_light,
            (76 + hammer_dx, 31 + hammer_dy + body_bob),
            (98 + hammer_dx, 30 + hammer_dy + body_bob), 2
        )
        pygame.draw.line(
            sprite, bronze, (70 + hammer_dx, 40 + hammer_dy + body_bob),
            (104 + hammer_dx, 42 + hammer_dy + body_bob), 2
        )
        pygame.draw.line(
            sprite, ember, (87 + hammer_dx, 30 + hammer_dy + body_bob),
            (92 + hammer_dx, 38 + hammer_dy + body_bob), 2
        )
        pygame.draw.line(
            sprite, ember_light, (92 + hammer_dx, 38 + hammer_dy + body_bob),
            (99 + hammer_dx, 43 + hammer_dy + body_bob), 1
        )

        if self.hit_flash_timer > 0:
            pygame.draw.rect(
                sprite, (255, 238, 216), pygame.Rect(34, 8, 62, 98), 2
            )

        # A brief ember trail makes the charge direction readable in motion.
        if self.state == "charging":
            direction_x, direction_y = self.charge_direction
            perpendicular_x, perpendicular_y = -direction_y, direction_x
            center_x, center_y = rect.center
            for offset in (-10, 0, 10):
                start = (
                    int(round(center_x - direction_x * 62 + perpendicular_x * offset)),
                    int(round(center_y - direction_y * 62 + perpendicular_y * offset)),
                )
                end = (
                    int(round(center_x - direction_x * 18 + perpendicular_x * offset)),
                    int(round(center_y - direction_y * 18 + perpendicular_y * offset)),
                )
                pygame.draw.line(screen, (175, 48, 31), start, end, 2)

        oriented_sprite = self._prepare_render_sprite(sprite)
        screen.blit(
            oriented_sprite,
            self._get_render_sprite_rect(rect),
        )

    def _prepare_render_sprite(self, sprite):
        """Crop, orient, and scale the artwork without tilting the warrior."""
        source_bounds = pygame.Rect(
            0,
            0,
            self.SPRITE_SOURCE_WIDTH,
            self.SPRITE_SOURCE_GROUND_Y,
        )
        grounded_sprite = sprite.subsurface(source_bounds).copy()

        # The artwork is authored facing right/front. A horizontal mirror is
        # sufficient for left-facing movement; never rotate the whole body.
        if self.facing_direction == "left":
            grounded_sprite = pygame.transform.flip(
                grounded_sprite, True, False
            )

        # pygame.transform.scale uses nearest-neighbour sampling, preserving
        # the crisp pixel-art edges while fitting the visible body to its
        # 48px physical footprint.
        return pygame.transform.scale(
            grounded_sprite,
            (self.SPRITE_RENDER_WIDTH, self.SPRITE_RENDER_HEIGHT),
        )

    def _get_render_sprite_rect(self, screen_rect):
        """Anchor the sprite's feet/shadow to the collision rectangle bottom."""
        render_rect = pygame.Rect(
            0,
            0,
            self.SPRITE_RENDER_WIDTH,
            self.SPRITE_RENDER_HEIGHT,
        )
        render_rect.midbottom = (screen_rect.centerx, screen_rect.bottom)
        return render_rect

    def render_telegraph(self, screen, camera):
        '''Render the charge lane and existing circular attack warnings.'''
        if not self.is_telegraphing:
            return

        if self.state == "charge_windup":
            if self.telegraph_position is None:
                return

            start_world = pygame.Rect(
                self.rect.centerx, self.rect.centery, 1, 1
            )
            target_world = pygame.Rect(
                int(self.telegraph_position[0]),
                int(self.telegraph_position[1]),
                1,
                1,
            )
            start = camera.apply(start_world).center
            target = camera.apply(target_world).center
            dx = target[0] - start[0]
            dy = target[1] - start[1]
            length = max(1.0, math.hypot(dx, dy))
            direction_x = dx / length
            direction_y = dy / length
            perpendicular_x = -direction_y
            perpendicular_y = direction_x
            half_width = 16

            left_start = (
                int(round(start[0] + perpendicular_x * half_width)),
                int(round(start[1] + perpendicular_y * half_width)),
            )
            right_start = (
                int(round(start[0] - perpendicular_x * half_width)),
                int(round(start[1] - perpendicular_y * half_width)),
            )
            left_end = (
                int(round(target[0] + perpendicular_x * half_width)),
                int(round(target[1] + perpendicular_y * half_width)),
            )
            right_end = (
                int(round(target[0] - perpendicular_x * half_width)),
                int(round(target[1] - perpendicular_y * half_width)),
            )

            pygame.draw.line(screen, (143, 35, 29), left_start, left_end, 3)
            pygame.draw.line(screen, (143, 35, 29), right_start, right_end, 3)
            pygame.draw.line(screen, (255, 91, 54), start, target, 2)

            arrow_base = (
                target[0] - direction_x * 18,
                target[1] - direction_y * 18,
            )
            arrow = [
                target,
                (
                    int(round(arrow_base[0] + perpendicular_x * 11)),
                    int(round(arrow_base[1] + perpendicular_y * 11)),
                ),
                (
                    int(round(arrow_base[0] - perpendicular_x * 11)),
                    int(round(arrow_base[1] - perpendicular_y * 11)),
                ),
            ]
            pygame.draw.polygon(screen, (255, 120, 67), arrow)
            pygame.draw.circle(screen, (255, 88, 48), target, 13, 2)

            fraction = max(
                0.0, min(1.0, self.state_timer / self.CHARGE_WINDUP)
            )
            countdown_radius = 8 + int(9 * (1.0 - fraction))
            pygame.draw.circle(
                screen, (255, 184, 91), start, countdown_radius, 2
            )
            return

        if self.telegraph_position is None:
            return

        world_x, world_y = self.telegraph_position
        world_point = pygame.Rect(int(world_x), int(world_y), 1, 1)
        center = camera.apply(world_point).topleft
        width, height = screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)

        if self.state == "slam_windup":
            radius = self.SLAM_RADIUS
            fill = (226, 49, 37, 48)
            edge = (255, 89, 55)
            inner = (255, 184, 94)
            duration = self.SLAM_WINDUP
        else:
            radius = self.PULSE_RADIUS
            fill = (239, 51, 34, 43)
            edge = (255, 75, 45)
            inner = (255, 173, 76)
            duration = self.PULSE_WINDUP

        pygame.draw.circle(overlay, fill, center, radius)
        screen.blit(overlay, (0, 0))
        pygame.draw.circle(screen, edge, center, radius, 4)
        pygame.draw.circle(screen, inner, center, max(3, radius - 9), 2)

        # A shrinking inner ring makes the warning countdown legible.
        fraction = max(0.0, min(1.0, self.state_timer / duration))
        inner_radius = max(3, int(radius * fraction))
        pygame.draw.circle(screen, edge, center, inner_radius, 2)

    def render_health_bar(self, screen):
        """Show the boss name and a dedicated full-width boss health meter."""
        if self.is_dead():
            return

        width, _ = screen.get_size()
        panel_width = min(540, width - 32)
        panel_height = 56
        panel = pygame.Rect(
            (width - panel_width) // 2,
            96,
            panel_width,
            panel_height,
        )
        pygame.draw.rect(screen, (3, 5, 8), panel.move(3, 4))
        pygame.draw.rect(screen, (12, 16, 22), panel)
        pygame.draw.rect(screen, (113, 63, 42), panel, 2)
        pygame.draw.rect(screen, (202, 144, 74), panel.inflate(-5, -5), 1)

        name = self.title_font.render(self.NAME, True, (245, 187, 103))
        health_text = self.health_font.render(
            f"{self.health:,} / {self.max_health:,}",
            True, (228, 222, 209),
        )
        screen.blit(name, (panel.left + 17, panel.top + 5))
        screen.blit(
            health_text,
            (panel.right - 17 - health_text.get_width(), panel.top + 8),
        )

        bar = pygame.Rect(
            panel.left + 17, panel.top + 32, panel.width - 34, 13
        )
        pygame.draw.rect(screen, (32, 18, 19), bar)
        ratio = max(0.0, min(1.0, self.health / self.max_health))
        fill_width = int(bar.width * ratio)
        if fill_width > 0:
            color = (238, 77, 43) if self.is_phase_two else (176, 41, 39)
            pygame.draw.rect(
                screen, color,
                pygame.Rect(bar.x, bar.y, fill_width, bar.height),
            )
            pygame.draw.line(
                screen, (255, 166, 104),
                (bar.x, bar.y), (bar.x + fill_width - 1, bar.y), 1,
            )
        pygame.draw.rect(screen, (77, 44, 36), bar, 1)
