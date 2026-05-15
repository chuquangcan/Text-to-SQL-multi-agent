"""
Schema Linking Tool
Extracts and analyzes database schema for SQL generation
"""

import json
import sqlite3
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from pydantic import BaseModel, Field


class ForeignKey(BaseModel):
    """Foreign key relationship"""
    from_: str = Field(alias="from", description="Source table.column")
    to: str = Field(description="Target table.column")


class SchemaLinkingOutput(BaseModel):
    """Output schema for schema linking"""
    tables: List[str]
    columns: Dict[str, List[str]]
    foreign_keys: List[ForeignKey]
    reasoning: str


@dataclass
class ColumnInfo:
    """Column information"""
    name: str
    type: str
    nullable: bool
    primary_key: bool


@dataclass
class TableInfo:
    """Table information"""
    columns: List[ColumnInfo]


async def get_complete_schema(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Extract complete schema from SQLite database
    
    Args:
        conn: SQLite connection object
        
    Returns:
        Dictionary containing tables and foreign keys information
    """
    schema: Dict[str, Any] = {
        'tables': {},
        'foreign_keys': []
    }
    
    
    try:
        # Connect to SQLite database
        cursor = conn.cursor()
        
        # Get all tables
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """)
        tables = [row[0] for row in cursor.fetchall()]
        print(f'  Found tables: {tables}')
        
        # Get information for each table
        for table_name in tables:
            # Get column information using PRAGMA
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns_data = cursor.fetchall()
            
            columns = []
            for col in columns_data:
                # col = (cid, name, type, notnull, dflt_value, pk)
                col_info = ColumnInfo(
                    name=col[1],
                    type=col[2],
                    nullable=not bool(col[3]),  # notnull flag
                    primary_key=bool(col[5])     # pk flag
                )
                columns.append(col_info)
            
            schema['tables'][table_name] = {
                'columns': [
                    {
                        'name': col.name,
                        'type': col.type,
                        'nullable': col.nullable,
                        'primary_key': col.primary_key
                    }
                    for col in columns
                ]
            }
            
            # Get foreign keys for this table
            cursor.execute(f"PRAGMA foreign_key_list({table_name})")
            fk_data = cursor.fetchall()
            
            for fk in fk_data:
                # fk = (id, seq, table, from, to, on_update, on_delete, match)
                schema['foreign_keys'].append({
                    'from': f"{table_name}.{fk[3]}",  # from column
                    'to': f"{fk[2]}.{fk[4]}"          # to table.column
                })
        return schema
        
    except sqlite3.Error as e:
        print(f'  Error reading database: {e}')
        raise
    except Exception as e:
        print(f'  Unexpected error: {e}')
        raise


def format_schema_for_prompt(schema: Dict[str, Any]) -> str:
    """
    Format schema for LLM prompt
    
    Args:
        schema: Schema dictionary from get_complete_schema
        
    Returns:
        Formatted string representation of the schema
    """
    output = '# Database Schema\n\n'
    
    for table_name, table_info in schema['tables'].items():
        output += f"## Table: {table_name}\n"
        output += "Columns:\n"
        
        for col in table_info['columns']:
            pk_marker = ' [PRIMARY KEY]' if col['primary_key'] else ''
            example = col.get('example_values')
            if example:
                pk_marker += f" [EXAMPLES: {', '.join(map(str, example))}]"
            output += f"  - {col['name']}: {col['type']}{pk_marker}\n"
        
        output += '\n'
    
    if schema['foreign_keys']:
        output += '## Foreign Key Relationships\n'
        for fk in schema['foreign_keys']:
            output += f"  - {fk['from']} -> {fk['to']}\n"
    
    return output


async def link_schema(conn: sqlite3.Connection) -> SchemaLinkingOutput:
    """
    Schema Linking Tool - Analyze database schema for a given question
    
    This would be called by LLM with structured reasoning.
    The actual schema linking logic would be done by the LLM.
    This tool provides the schema information.
    
    Args:
        conn: SQLite connection object
        
    Returns:
        Schema linking output with tables, columns, and foreign keys
    """
    schema = await get_complete_schema(conn)
    
    # Return placeholder - actual linking done by LLM
    return SchemaLinkingOutput(
        tables=[],
        columns={},
        foreign_keys=[],
        reasoning='Schema extracted, awaiting LLM analysis'
    )


# Tool definition for agent frameworks
schema_linking_tool = {
    'name': 'link_schema',
    'description': 'Analyze the database schema and identify relevant tables and columns for the given question',
    'connection': 'sqlite3.Connection',
    'execute': link_schema
}

import sqlite3
from typing import Dict, Any, Set


NUMERIC_TYPES = {
    "INT", "INTEGER",
    "REAL", "FLOAT", "DOUBLE",
    "NUMERIC", "DECIMAL"
}


async def is_numeric_type(col_type: str) -> bool:
    if not col_type:
        return False
    return any(t in col_type.upper() for t in NUMERIC_TYPES)


async def truncate_value(value, max_len: int = 10):
    if isinstance(value, str) and len(value) > max_len:
        return value[:max_len] + "etc"
    return value


async def extract_distinct_values(
    cursor: sqlite3.Cursor,
    table: str,
    column: str,
    limit: int = 10,
    max_len: int = 10
):
    cursor.execute(f"""
        SELECT DISTINCT {column}
        FROM {table}
        WHERE {column} IS NOT NULL
        LIMIT {limit}
    """)
    values = [row[0] for row in cursor.fetchall()]
    return [await truncate_value(v, max_len) for v in values]


async def get_foreign_key_columns(cursor: sqlite3.Cursor, table: str) -> Set[str]:
    cursor.execute(f"PRAGMA foreign_key_list({table})")
    return {row[3] for row in cursor.fetchall()}


async def build_complete_semantic_schema(
    conn: sqlite3.Connection,
    value_limit: int = 10,
    truncate_len: int = 10
) -> Dict[str, Any]:
    """
    Merge get_complete_schema + build_semantic_schema

    - Always keep full schema (tables, columns, types, PK, nullable)
    - Only add example_values for semantic columns
    """

    cursor = conn.cursor()

    schema: Dict[str, Any] = {
        "tables": {},
        "foreign_keys": []
    }

    # ---- Get tables ----
    cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """)
    tables = [row[0] for row in cursor.fetchall()]

    for table in tables:
        # ---- FK columns ----
        fk_columns = await get_foreign_key_columns(cursor, table)

        # ---- Columns ----
        cursor.execute(f"PRAGMA table_info({table})")
        columns_info = cursor.fetchall()

        columns_out = []

        for col in columns_info:
            # (cid, name, type, notnull, dflt_value, pk)
            col_name = col[1]
            col_type = col[2] or ""
            is_pk = bool(col[5])

            col_entry: Dict[str, Any] = {
                "name": col_name,
                "type": col_type,
                "primary_key": is_pk
            }

            # ---- Semantic enrichment (optional) ----
            is_should = await should_extract_values(
                col_name=col_name,
                col_type=col_type,
                is_pk=is_pk,
                fk_columns=fk_columns
            )
            if is_should:
                try:
                    values = await extract_distinct_values(
                        cursor,
                        table,
                        col_name,
                        limit=value_limit,
                        max_len=truncate_len
                    )
                    if values:
                        col_entry["example_values"] = values
                except Exception:
                    pass

            columns_out.append(col_entry)

        schema["tables"][table] = {
            "columns": columns_out
        }

        # ---- Foreign keys ----
        cursor.execute(f"PRAGMA foreign_key_list({table})")
        for fk in cursor.fetchall():
            schema["foreign_keys"].append({
                "from": f"{table}.{fk[3]}",
                "to": f"{fk[2]}.{fk[4]}"
            })

    return schema

async def should_extract_values(
    col_name: str,
    col_type: str,
    is_pk: bool,
    fk_columns: Set[str]
) -> bool:
    col_name_l = col_name.lower()

    if is_pk:
        return False

    if col_name_l == "id" or col_name_l.endswith("_id"):
        return False

    if col_name in fk_columns:
        return False

    if col_name_l in {"created_at", "create_at", "updated_at"}:
        return False

    if await is_numeric_type(col_type):
        return False

    return True




# Example usage
if __name__ == '__main__':
    # import asyncio
    
    # async def test_schema_tool():
    #     db_path = '/mnt/banana/student/hldai/classroom_monitoring_db/classroom_monitoring.db'
    #     conn = sqlite3.connect(db_path)
    #     # Test schema extraction
    #     print('Testing schema extraction...')
    #     schema = await get_complete_schema(conn)
        
    #     print(f"\nFound {len(schema['tables'])} tables:")
    #     for table_name in schema['tables'].keys():
    #         print(f"  - {table_name}")
        
    #     print(f"\nFound {len(schema['foreign_keys'])} foreign key relationships")
        
    #     # Test schema formatting
    #     print('\nFormatted schema:')
    #     print(format_schema_for_prompt(schema))
    #     print("fully shema raw")
    #     print(schema)
    
    # asyncio.run(test_schema_tool())
    import asyncio
        
    async def test_schema_tool():
        db_path = '/mnt/banana/student/hldai/classroom_monitoring_db/classroom_monitoring.db'
        conn = sqlite3.connect(db_path)
        res = await build_complete_semantic_schema(conn)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print(format_schema_for_prompt(res))
    
    asyncio.run(test_schema_tool())