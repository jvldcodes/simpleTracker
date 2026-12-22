import sqlite3
from pathlib import Path

DEFAULT_DB = "tracker.db" #we use these constants to get the db file and the schema file for the functions
SCHEMA_PATH = Path(__file__).resolve().parents[2]/"schema.sql" #This whole command gives us the path for schema sql 2 parents folders above


def get_connection(db_path=DEFAULT_DB):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")#we need this command first because we aren`t reading schema at this point
    conn.row_factory = sqlite3.Row # tells sqlite to return rows that can be accessed by column name
    return conn

def init_db(db_path=DEFAULT_DB):
    conn = get_connection(db_path)
    schema = SCHEMA_PATH.read_text() #we read the whole schema file because it contains the instructions
    conn.executescript(schema) #then execute the whole text as commands to create the formatted databases
    conn.close() #close the connection

#we can test these two functions by running them in a simple python command and an sqlite3 command to show the tables created:
# PYTHONPATH=src python -c "from tracker import db; db.init_db('test.db'); db.init_db('test.db')"
# sqlite3 test.db ".tables"
