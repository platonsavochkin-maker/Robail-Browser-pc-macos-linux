import unittest
from game2048 import merge, move

class GameTests(unittest.TestCase):
    def test_merge_once(self):
        self.assertEqual(merge([2, 2, 2, 2]), ([4, 4, 0, 0], 8))
        self.assertEqual(merge([4, 0, 4, 8]), ([8, 8, 0, 0], 8))

    def test_directions(self):
        board = [[2, 0, 2, 0], [2, 0, 0, 0], [0, 0, 0, 0], [2, 0, 0, 0]]
        left, score = move(board, "left")
        self.assertEqual(left[0], [4, 0, 0, 0])
        self.assertEqual(score, 4)
        up, score = move(board, "up")
        self.assertEqual([row[0] for row in up], [4, 2, 0, 0])
        self.assertEqual(score, 4)
        right, _ = move(board, "right")
        self.assertEqual(right[0], [0, 0, 0, 4])
        down, _ = move(board, "down")
        self.assertEqual([row[0] for row in down], [0, 0, 2, 4])

if __name__ == "__main__":
    unittest.main()
