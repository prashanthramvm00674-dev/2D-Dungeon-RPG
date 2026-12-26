"""Tests for the Ashen Titan's telegraphs, dodge windows, and second phase."""

import sys
from pathlib import Path

import pygame

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from entities.dungeon_boss import DungeonBoss


class FakePlayer:
    def __init__(self, position=(110, 110)):
        self.rect = pygame.Rect(position[0], position[1], 40, 40)
        self.health = 100
        self.damage_taken = []

    def take_damage(self, damage):
        self.damage_taken.append(damage)
        self.health = max(0, self.health - damage)


class NoMovementWorld:
    TILE_SIZE = 40

    def find_path(self, start, goal):
        return [start, goal]

    def collides_with_wall(self, rect):
        return False


class IdentityCamera:
    def apply(self, rect):
        return rect.copy()


def test_boss_rebuilds_empty_path_when_off_tile_grid():
    """A boss without a route must recover even when off the tile grid."""
    boss = DungeonBoss(41, 40)
    player = FakePlayer(position=(240, 40))
    world = NoMovementWorld()

    boss.update(player, 0.1, world)

    assert boss.rect.x > 41, (
        "Boss remained stationary with no path at an unaligned position."
    )
    assert boss.path, "Boss should have calculated a fresh movement path."
    print("[PASS] Boss recovers an empty path from an unaligned position.")


def test_charge_windup_locks_direction_and_can_be_dodged():
    boss = DungeonBoss(100, 100)
    boss.charge_cooldown = 0.0
    player = FakePlayer(position=(310, 110))
    world = NoMovementWorld()

    boss.update(player, 0.016, world)
    assert boss.state == "charge_windup"
    assert boss.is_telegraphing
    assert boss.telegraph_position == player.rect.center
    assert boss.facing_direction == "right"

    # Render the charge lane warning as well as the direction-facing sprite.
    screen = pygame.Surface((800, 600))
    boss.render(screen, IdentityCamera())
    boss.render_telegraph(screen, IdentityCamera())

    locked_direction = boss.charge_direction
    player.rect.topleft = (310, 300)
    boss.update(player, boss.CHARGE_WINDUP + 0.01, world)
    assert boss.state == "charging"
    assert boss.charge_direction == locked_direction

    boss.update(player, 0.20, world)
    assert boss.rect.x > 100
    assert player.damage_taken == []


def test_charge_hits_player_who_stays_in_its_lane():
    boss = DungeonBoss(100, 100)
    boss.charge_cooldown = 0.0
    player = FakePlayer(position=(310, 110))
    world = NoMovementWorld()

    boss.update(player, 0.016, world)
    assert boss.state == "charge_windup"
    boss.update(player, boss.CHARGE_WINDUP + 0.01, world)
    assert boss.state == "charging"
    boss.update(player, boss.CHARGE_DURATION, world)

    assert player.damage_taken == [boss.CHARGE_DAMAGE]
    assert boss.state == "recover"


def test_charge_stops_if_a_wall_appears_during_the_charge():
    class ToggleBlockingWorld(NoMovementWorld):
        def __init__(self):
            self.blocked = False

        def collides_with_wall(self, rect):
            return self.blocked and rect.right > 180

    boss = DungeonBoss(100, 100)
    boss.charge_cooldown = 0.0
    player = FakePlayer(position=(310, 110))
    world = ToggleBlockingWorld()

    boss.update(player, 0.016, world)
    assert boss.state == "charge_windup"

    boss.update(player, boss.CHARGE_WINDUP + 0.01, world)
    assert boss.state == "charging"

    # Preserve the runtime wall check even if the lane becomes blocked after
    # the warning has completed.
    world.blocked = True
    boss.update(player, boss.CHARGE_DURATION, world)

    assert boss.state == "recover"
    assert boss.rect.right <= 180
    assert player.damage_taken == []


def test_charge_rejects_a_wall_blocked_lane():
    class BlockingWorld(NoMovementWorld):
        def collides_with_wall(self, rect):
            return rect.right > 180

    boss = DungeonBoss(100, 100)
    boss.charge_cooldown = 0.0
    player = FakePlayer(position=(310, 110))
    world = BlockingWorld()

    boss.update(player, 0.016, world)

    assert boss.state == "approach"
    assert boss.telegraph_position is None
    assert boss.charge_cooldown == 0.0
    assert player.damage_taken == []


def test_charge_does_not_trigger_beyond_actual_reach():
    boss = DungeonBoss(100, 100)
    boss.charge_cooldown = 0.0
    player = FakePlayer(position=(430, 110))

    boss.update(player, 0.016, NoMovementWorld())

    assert boss.state == "approach"
    assert boss.telegraph_position is None
    assert boss.charge_cooldown == 0.0


def test_charge_can_trigger_near_its_maximum_reachable_distance():
    boss = DungeonBoss(100, 100)
    boss.charge_cooldown = 0.0
    player = FakePlayer(position=(360, 110))

    boss.update(player, 0.016, NoMovementWorld())

    assert boss.state == "charge_windup"
    assert boss.telegraph_position == player.rect.center


def test_slam_is_telegraphed_and_can_be_dodged():
    boss = DungeonBoss(100, 100)
    player = FakePlayer()
    world = NoMovementWorld()

    boss.update(player, 0.016, world)
    assert boss.state == "slam_windup"
    assert boss.is_telegraphing
    assert boss.telegraph_position == player.rect.center

    # The target is locked at windup start; moving away avoids the slam.
    player.rect.topleft = (450, 420)
    boss.update(player, boss.SLAM_WINDUP + 0.01, world)
    assert player.damage_taken == []
    assert boss.state == "recover"
    assert not boss.is_telegraphing


def test_slam_damages_a_player_who_stays_in_the_warning():
    boss = DungeonBoss(100, 100)
    player = FakePlayer()
    world = NoMovementWorld()

    boss.update(player, 0.016, world)
    boss.update(player, boss.SLAM_WINDUP + 0.01, world)

    assert player.damage_taken == [boss.SLAM_DAMAGE]
    assert boss.state == "recover"


def test_phase_two_shockwave_has_a_warning_and_can_hit():
    boss = DungeonBoss(100, 100)
    boss.health = boss.max_health // 2
    boss.special_cooldown = 0.0
    player = FakePlayer()
    world = NoMovementWorld()

    boss.update(player, 0.016, world)
    assert boss.is_phase_two
    assert boss.state == "pulse_windup"
    assert boss.is_telegraphing

    boss.update(player, boss.PULSE_WINDUP + 0.01, world)
    assert player.damage_taken == [boss.PULSE_DAMAGE]
    assert boss.state == "recover"


def test_damage_is_clamped_and_death_is_stable():
    boss = DungeonBoss(100, 100)
    boss.take_damage(125)
    assert boss.health == boss.max_health - 125
    boss.take_damage(10000)
    assert boss.health == 0
    assert boss.is_dead()
    boss.take_damage(100)
    assert boss.health == 0


def test_boss_sprite_stays_upright_and_ground_anchored():
    """All facings stay vertical; left-facing art mirrors horizontally only."""
    pygame.init()
    boss = DungeonBoss(100, 100)
    source = pygame.Surface((128, 128), pygame.SRCALPHA)
    pygame.draw.rect(source, (220, 40, 40, 255), pygame.Rect(12, 10, 8, 8))

    rendered = {}
    for direction in ("up", "right", "down", "left"):
        boss.facing_direction = direction
        rendered[direction] = boss._prepare_render_sprite(source)
        assert rendered[direction].get_size() == (80, 74)

    # The marker remains in the upper-left for vertical/right facings.
    # At the 80x74 render scale, the source marker's top row maps to y=7.
    # Sampling y=7 avoids the transparent source row immediately above it.
    for direction in ("up", "right", "down"):
        assert rendered[direction].get_at((8, 7)).a == 255
        assert rendered[direction].get_at((71, 7)).a == 0

    # Left-facing art mirrors left-to-right, without exchanging top and side.
    assert rendered["left"].get_at((71, 7)).a == 255
    assert rendered["left"].get_at((8, 7)).a == 0

    collision_rect = pygame.Rect(100, 200, 48, 48)
    render_rect = boss._get_render_sprite_rect(collision_rect)
    assert render_rect.midbottom == collision_rect.midbottom
    assert render_rect.size == (80, 74)
    assert collision_rect.size == (48, 48), (
        "Visual scaling must not change the boss physical hitbox."
    )
    assert render_rect.centerx == collision_rect.centerx
    assert render_rect.bottom == collision_rect.bottom

    pygame.quit()


def test_boss_art_telegraph_and_health_bar_render():
    pygame.init()
    screen = pygame.display.set_mode((800, 600))
    boss = DungeonBoss(100, 100)
    boss.update(FakePlayer(), 0.016, NoMovementWorld())

    boss.render(screen, IdentityCamera())
    boss.render_telegraph(screen, IdentityCamera())
    boss.render_health_bar(screen)

    assert boss.is_telegraphing
    pygame.quit()


def main():
    pygame.init()
    test_boss_rebuilds_empty_path_when_off_tile_grid()
    test_charge_windup_locks_direction_and_can_be_dodged()
    test_charge_hits_player_who_stays_in_its_lane()
    test_charge_stops_if_a_wall_appears_during_the_charge()
    test_charge_rejects_a_wall_blocked_lane()
    test_charge_does_not_trigger_beyond_actual_reach()
    test_charge_can_trigger_near_its_maximum_reachable_distance()
    test_slam_is_telegraphed_and_can_be_dodged()
    test_slam_damages_a_player_who_stays_in_the_warning()
    test_phase_two_shockwave_has_a_warning_and_can_hit()
    test_damage_is_clamped_and_death_is_stable()
    test_boss_sprite_stays_upright_and_ground_anchored()
    test_boss_art_telegraph_and_health_bar_render()
    print(
        "Boss tests passed: charge wind-up/dodge/hit/wall collision, "
        "telegraphed slam, phase-two pulse, damage bounds, rendering, and health bar."
    )


if __name__ == "__main__":
    main()
