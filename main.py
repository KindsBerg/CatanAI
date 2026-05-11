from src.game_state import GameState
from src.gui import CatanGUI


def main():
    game_state = GameState()
    gui = CatanGUI(game_state)
    gui.run()


if __name__ == "__main__":
    main()