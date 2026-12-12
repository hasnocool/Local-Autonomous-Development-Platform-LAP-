import unittest

from src.answer import answer


class AnswerTests(unittest.TestCase):
    def test_answer_is_fully_implemented(self) -> None:
        self.assertEqual(answer(), 42)


if __name__ == "__main__":
    unittest.main()
