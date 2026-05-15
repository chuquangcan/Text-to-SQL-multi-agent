import sqlite3
from pathlib import Path

class SQLiteTool():
    def __init__(self, db_path: str, schema_path: str):
        self.db_path = db_path
        self.schema_path = schema_path
        self.conn = self.connect_sqlite(db_path)

    def connect_sqlite(self, db_path: str) -> sqlite3.Connection:
        """
        Connect to SQLite database
        """
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row  # trả về dict-like
        return conn


    def execute_sql_file(self, conn: sqlite3.Connection, schema_path: str):
        """
        Execute .sql file (schema / seed data)
        """
        sql_path = Path(schema_path)
        if not sql_path.exists():
            raise FileNotFoundError(f"{schema_path} not found")

        with open(sql_path, "r", encoding="utf-8") as f:
            sql_script = f.read()

        conn.executescript(sql_script)
        conn.commit()


    async def execute_query(
        self,
        query: str,
        params: tuple = None
        ):
        """
        Execute SQL query.
        - Success (SELECT): return List[str]
        - Success (WRITE): return {"rows_affected": int}
        - Error: return {"error": "..."}
        """
        cursor = self.conn.cursor()

        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            # SELECT
            if query.strip().lower().startswith("select"):
                rows = cursor.fetchall()

                formatted_rows = []
                for row in rows:
                    line = " | ".join(f"{key}={row[key]}" for key in row.keys())
                    formatted_rows.append(line)

                return {
                    "success": True,
                    "result": formatted_rows,
                    "row_count": len(formatted_rows),
                    "execution_time_ms": 0
                }

            # INSERT / UPDATE / DELETE
            self.conn.commit()
            return {
                "success": True,
                "result": formatted_rows,
                "row_count": len(formatted_rows),
                "execution_time_ms": 0
            }

        except Exception as e:
            # KHÔNG commit
            self.conn.rollback()
            print("SQL Execution Error:", str(e), "for query:", query)
            return {
                "success": False,
                "result": None,
                "error": str(e),
                "execution_time_ms": 0
            }

    def validate_sql(self, query: str) -> dict:
        """
        Kiểm tra cú pháp SQL bằng cách dùng EXPLAIN QUERY PLAN.
        Không thực thi câu lệnh, chỉ kiểm tra logic.
        """
        conn = None
        try:
            cursor = self.conn.cursor()
            
            # EXPLAIN QUERY PLAN là cách nhẹ nhất để check cú pháp trong SQLite
            cursor.execute(f"EXPLAIN QUERY PLAN {query}")
            
            return {"valid": True}
        except sqlite3.Error as e:
            return {"valid": False, "error": str(e)}
        finally:
            if conn:
                conn.close()


    def list_tables(self):
        """
        List all tables in SQLite database
        """
        query = """
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        AND name NOT LIKE 'sqlite_%';
        """
        cursor = self.conn.execute(query)
        return [row["name"] for row in cursor.fetchall()]

    def get_table_schema(self, table_name: str):
        """
        Get column-level schema info of a table
        """
        query = f"PRAGMA table_info({table_name});"
        cursor = self.conn.execute(query)

        return [
            {
                "cid": row["cid"],
                "name": row["name"],
                "type": row["type"],
                "not_null": bool(row["notnull"]),
                "default": row["dflt_value"],
                "primary_key": bool(row["pk"]),
            }
            for row in cursor.fetchall()
        ]


    def inspect_database(self):
        """
        Print full database structure
        """
        tables = self.list_tables()

        db_info = {}
        for table in tables:
            db_info[table] = self.get_table_schema(table)
        return db_info

    def has_any_data(self) -> bool:
        tables = self.conn.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table'
            AND name NOT LIKE 'sqlite_%';
        """).fetchall()

        for row in tables:
            table = row["name"]
            count = self.conn.execute(
                f"SELECT COUNT(*) AS cnt FROM {table}"
            ).fetchone()["cnt"]

            if count > 0:
                return True

        return False


if __name__ == "__main__":
    # Example usage
    SQL_DATABASE = "/mnt/banana/student/hldai/classroom_monitoring_db/classroom_monitoring.db"
    SQL_SCHEMA = "/mnt/banana/student/hldai/classroom_monitoring_db/database_schema_sqlite.sql"
    db_tool = SQLiteTool(SQL_DATABASE, SQL_SCHEMA)

    print("Tables in database:", db_tool.list_tables())
    print("Database schema:", db_tool.inspect_database())

    query = """
SELECT person_id, COUNT(*) as act_count FROM actions a JOIN persons p ON a.person_id = p.id WHERE p.video_id = 3 GROUP BY person_id ORDER BY act_count DESC LIMIT 1;
"""
    async def run_query():
        result = await db_tool.execute_query(query)
        print("Query result:", result)

    import asyncio
    asyncio.run(run_query())