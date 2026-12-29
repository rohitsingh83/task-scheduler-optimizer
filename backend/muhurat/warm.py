"""Compiles everything in advance, so that the first plan does not wait."""
from .lab import steps_greedy, steps_prices, steps_tree
from .scenarios import repairs, wedding
from .solve import Solver


def main():
    steps_greedy(), steps_prices(), steps_tree()
    for s in (wedding(), repairs()):
        Solver(s, "on_time", "best", 1.0).run()
    print("Ready.")


if __name__ == "__main__":
    main()
