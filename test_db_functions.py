
import unittest
import pymysql
import db_funcs
import datetime
from db_funcs import db_host, db_name, db_user, db_pass


class TestDatabaseFunctions(unittest.TestCase):

    def setUp(self):
        self.connection = pymysql.connect(
            host=db_host,
            database=db_name,
            user=db_user,
            password=db_pass
        )

        self.cursor = self.connection.cursor()

        # Reset Comments table before each test
        self.cursor.execute("DELETE FROM trailblazer.Comments;")
        self.connection.commit()

        # Insert the comments needed for get_comments() tests
        self.cursor.execute(
            """
            INSERT INTO trailblazer.Comments
            (trail_id, comment, name, date)
            VALUES
            (1, 'test comment. This was a nice trail!',
             'Example Commenter', '2026-12-06 06:22:15'),
            (1, 'another test comment. The other guy is delusional',
             'Example hater', '2026-12-06 06:22:15');
            """
        )

        self.connection.commit()

    def tearDown(self):
        self.cursor.close()
        self.connection.close()

    # ----------------------------------
    # get_comments() tests
    # ----------------------------------

    def test_get_comments_valid_ID(self):
        result = db_funcs.get_comments(1)

        expected = (
            (
                "test comment. This was a nice trail!",
                "Example Commenter",
                datetime.datetime(2026, 12, 6, 6, 22, 15)
            ),
            (
                "another test comment. The other guy is delusional",
                "Example hater",
                datetime.datetime(2026, 12, 6, 6, 22, 15)
            )
        )

        self.assertEqual(result, expected)

    def test_get_comments_negative_ID(self):
        self.assertFalse(db_funcs.get_comments(-1))

    def test_get_comments_0_ID(self):
        self.assertFalse(db_funcs.get_comments(0))

    def test_get_comments_absurdly_large_ID(self):
        self.assertFalse(db_funcs.get_comments(1000000000))

    @unittest.skip("String IDs are not currently being tested.")
    def test_get_comments_str_ID(self):
        self.assertFalse(db_funcs.get_comments("1"))

    # ----------------------------------
    # make_comment() tests
    # ----------------------------------

    def test_make_comment(self):
        # Arrange
        trail_id = 2
        comment = "This was an excellent trail!"
        name = "Test User"

        # Act
        result = db_funcs.make_comment(trail_id, comment, name)

        # Assert: function returns True
        self.assertTrue(result)

        # Assert: comment was actually inserted
        self.cursor.execute(
            """
            SELECT comment, name
            FROM trailblazer.Comments
            WHERE trail_id = %s;
            """,
            (trail_id,)
        )

        inserted_comments = self.cursor.fetchall()

        expected = (
            (comment, name),
        )

        self.assertEqual(inserted_comments, expected)

    def test_make_comment_negative_trail_ID(self):
        with self.assertRaises(pymysql.err.IntegrityError):
            db_funcs.make_comment(
                -1,
                "This trail should not exist.",
                "Test User"
            )

    def test_make_comment_0_trail_ID(self):
        with self.assertRaises(pymysql.err.IntegrityError):
            db_funcs.make_comment(
                0,
                "This trail should not exist.",
                "Test User"
            )

    def test_make_comment_1B_trail_ID(self):
        with self.assertRaises(pymysql.err.IntegrityError):
            db_funcs.make_comment(
                1000000000,
                "This trail should not exist.",
                "Test User"
            )

    def test_get_all_trails_valid(self):
        # Act
        result = db_funcs.get_all_trails()

        # Assert
        self.assertIsInstance(result, tuple)

        # Verify that every trail is represented as a tuple
        for trail in result:
            self.assertIsInstance(trail, tuple)

            # Each trail should contain 10 fields
            self.assertEqual(len(trail), 10)

        # Verify that at least one trail was returned
        self.assertGreater(len(result), 0)


if __name__ == "__main__":
    unittest.main()
