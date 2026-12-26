import sys
import math
from pathlib import Path

import pygame

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from entities.dungeon_boss import DungeonBoss
from world.world import World


class FakePlayer:
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, 40, 40)
        self.health = 100

    def take_damage(self, damage):
        self.health = max(0, self.health - damage)


def main():
    pygame.init()
    pygame.display.set_mode((1, 1))

    try:
        world = World()

        # Reproduces the turning route that previously stalled after 40 px.
        start_tile = (55, 32)
        goal_tile = (9, 31)
        tile_size = world.TILE_SIZE

        boss = DungeonBoss(
            start_tile[0] * tile_size,
            start_tile[1] * tile_size,
        )
        player = FakePlayer(
            goal_tile[0] * tile_size,
            goal_tile[1] * tile_size,
        )

        assert not world.collides_with_wall(boss.rect), (
            "Test start position is no longer safe."
        )
        assert not world.collides_with_wall(
            pygame.Rect(
                player.rect.x, player.rect.y,
                boss.rect.width, boss.rect.height,
            )
        ), "Test goal position is no longer suitable."

        start_position = boss.rect.topleft
        initial_distance = math.dist(boss.rect.center, player.rect.center)
        moved_axes = set()

        print("=== Boss Clearance-Path Navigation Test ===")
        print(f"Start tile: {start_tile}")
        print(f"Goal tile: {goal_tile}")
        print(f"Initial distance: {initial_distance:.1f} pixels")

        for _ in range(90):
            distance = math.dist(boss.rect.center, player.rect.center)

            # Keep this test focused on navigation, not the slam attack.
            if distance <= boss.SLAM_RANGE + 35:
                break

            before = boss.rect.topleft
            boss.update(player, 0.1, world)

            if boss.rect.x != before[0]:
                moved_axes.add("horizontal")
            if boss.rect.y != before[1]:
                moved_axes.add("vertical")

            assert not world.collides_with_wall(boss.rect), (
                f"Boss collided with a wall at {boss.rect.topleft}."
            )

        final_distance = math.dist(boss.rect.center, player.rect.center)
        displacement = math.dist(start_position, boss.rect.topleft)

        print(f"Ending position: {boss.rect.topleft}")
        print(f"Distance travelled: {displacement:.1f} pixels")
        print(f"Distance to player: {final_distance:.1f} pixels")
        print(f"Movement axes used: {sorted(moved_axes)}")

        assert displacement > 100, (
            "Boss failed to make sufficient progress on the turning route."
        )
        assert len(moved_axes) == 2, (
            "Boss did not demonstrate both horizontal and vertical movement."
        )
        assert final_distance < initial_distance - 100, (
            "Boss did not close the distance to the player."
        )

        print("[PASS] Boss follows a turning route without wall collisions.")

    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
