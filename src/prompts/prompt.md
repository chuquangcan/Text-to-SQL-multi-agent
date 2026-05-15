### Task
Generate a SQLite query to answer [QUESTION]{user_question}[/QUESTION]

### Instructions
- You MUST strictly use SQLite syntax.
- Use SQLite syntax. SQLite does not support ILIKE.
- If you cannot answer the question with the available database schema, return 'I do not know'.

### SQLite Database Schema
The query will run on a database with the following schema:
{table_metadata_string}

### Answer
Given the database schema, here is the SQLite query that answers [QUESTION]{user_question}[/QUESTION]
[SQL]