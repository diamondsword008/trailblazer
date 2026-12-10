import pymysql
from dotenv import load_dotenv
import os

load_dotenv()
db_host = os.getenv("DB_HOST")
db_name = os.getenv("DB_NAME")
db_user = os.getenv("DB_USER")
db_pass = os.getenv("DB_PASS")

def get_comments(trail_id: int):
    """Gets all comments for a specific trail. Returns a tuple of tuples. The order is (comment, name, date)."""
    connection = pymysql.connect(host=db_host, database=db_name, user=db_user, password=db_pass)
    cursor = connection.cursor()
    cursor.execute(f"SELECT comment, name, date FROM trailblazer.Comments WHERE trail_id = {trail_id};")
    query = cursor.fetchall()
    cursor.close()
    return query

def make_comment(trail_id: int, comment: str, name: str):
    """Upload a comment to the database. The database automatically generates the comment id and the date. Returns True on success."""
    # INSERT INTO Comments (trail_id, comment, name) VALUES 
    connection = pymysql.connect(host=db_host, database=db_name, user=db_user, password=db_pass)
    cursor = connection.cursor()
    cursor.execute(f"INSERT INTO trailblazer.Comments (trail_id, comment, name) VALUES ({trail_id}, '{comment}', '{name}');")
    connection.commit()
    cursor.close()
    return True

def get_all_trails():
    """Gets all trail info. Returns a tuple of tuples. The order is (trail_id, name, type, surface, diff, length, address, notes, th_lat, th_lon)"""
    connection = pymysql.connect(host=db_host, database=db_name, user=db_user, password=db_pass)
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM trailblazer.TrailInfo;")
    query = cursor.fetchall()
    cursor.close()
    return query

def add_trail(name: str, type: str, surface: str, difficulty: str, length: float, address: str, lat: float, lon: float, notes: None | str=None):
    """Adds a trail to the database. 
    Type must be either 'Park', 'Trail', or 'Bike Path'.
    Surface must be either 'Dirt', 'Gravel', or 'Paved'.
    Difficulty must be either 'Easy', 'Moderate', or 'Hard'. 
    Returns True on completion."""
    notes1 = "NULL" if notes == None else notes
    connection = pymysql.connect(host=db_host, database=db_name, user=db_user, password=db_pass)
    cursor = connection.cursor()
    cursor.execute(f"INSERT INTO trailblazer.TrailInfo (name, type, surface, diff, length, address, notes, th_lat, th_lon) VALUES ('{name}', '{type}', '{surface}', '{difficulty}', '{length}', '{address}', '{notes1}', '{lat}', '{lon}');")
    connection.commit()
    cursor.close()
    return True    

def get_trail_segments(trail_id: int):
    """Gets all trail segment data for the specified trail_id. Returns a tuple of tuples. The order is (lat1, lon1, lat2, lon2)"""
    connection = pymysql.connect(host=db_host, database=db_name, user=db_user, password=db_pass)
    cursor = connection.cursor()
    cursor.execute(f"SELECT lat1, lon1, lat2, lon2 FROM trailblazer.TrailSegments WHERE trail_id = {trail_id};")
    query = cursor.fetchall()
    cursor.close()
    return query

if __name__ == "__main__":
    pass
    # add_trail("River Drive Park", "Park", "Paved", "Easy", 0, "J9C6+XW, Des Moines, IA 50313", 41.6225468, -93.6383389, "fuckass address lmao")