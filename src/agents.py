"""
SQL-of-Thought: Multi-agent Text-to-SQL with Guided Error Correction
"""

import os
import json
import sys
from pathlib import Path
from dotenv import load_dotenv

from src.utils.extract_json import extract_json
from src.utils.render_prompt import render_prompt

# Import custom tools (you'll need to create these)
from src.tools.schema_tool import get_complete_schema, format_schema_for_prompt, build_complete_semantic_schema
from src.tools.sql_serve import SQLiteTool

# Load environment variables
load_dotenv()

# Configuration
BASE_DIR = Path(__file__).parent
DB_PATH = os.getenv('DB_PATH')
ERROR_TAXONOMY_PATH = os.getenv('ERROR_TAXONOMY_PATH')
MAX_CORRECTION_ATTEMPTS = int(os.getenv('MAX_CORRECTION_ATTEMPTS', '3'))

TEMPERATURE = float(os.getenv('TEMPERATURE', '0'))

from typing import Tuple, Dict, Set


async def schema_linking_agent(question: str, schema: dict, model) -> dict:
    """Agent 1: Schema Linking"""
    print('\n📊 [Schema Linking Agent] Analyzing question...')
    
    prompt = render_prompt(BASE_DIR / 'prompts/schema-linking.md', {
        "question": question,
        "schema": format_schema_for_prompt(schema)
    })
    is_valid = False
    tmp_prompt = prompt
    result = None
    error_message = None
    response = model.run_inference(tmp_prompt, temperature=TEMPERATURE, max_output_tokens=1024)
    print("Schema Linking Response:", response)
    result = extract_json(response)
    print(f"the answer in {i} th: \n{result}\n And it's valid: {is_valid}, and error: {error_message}")
    result.pop('chain_of_thought', None)
    print('  ✓ Identified tables:', result.get('tables', []))
    print({
        "question": question,
        "relevant_tables": ', '.join(result.get('tables', [])),
        "relevant_columns": json.dumps(result.get('columns', {}))
    })
    return result


async def subproblem_agent(question: str, linked_schema: dict, model) -> dict:
    """Agent 2: Subproblem Identification"""
    print('\n🧩 [Subproblem Agent] Breaking down query...')

    prompt = render_prompt(BASE_DIR / 'prompts/sub-problems.md', {
        "question": question,
        "relevant_tables": ', '.join(linked_schema.get('tables', [])),
        "relevant_columns": json.dumps(linked_schema.get('columns', {})),
        "joins": json.dumps(linked_schema.get('foreign_keys', {}))
    })
    
    response = model.run_inference(prompt, temperature=TEMPERATURE)
    result = extract_json(response)
    print('  ✓ Identified clauses:', list(result.get('clauses', {}).keys()))
    return result


async def query_plan_agent(question: str, linked_schema: dict, subproblems: dict, model) -> dict:
    """Agent 3: Query Plan Generation (Chain-of-Thought)"""
    print('\n🤔 [Query Plan Agent] Generating execution plan...')
    
    prompt = render_prompt(BASE_DIR / 'prompts/query-planning.md', {
        "question": question,
        "tables": ', '.join(linked_schema.get('tables', [])),
        "columns": json.dumps(linked_schema.get('columns', {}), indent=2),
        "foreign_keys": json.dumps(linked_schema.get('foreign_keys', {}), indent=2),
        "subproblems": json.dumps(subproblems.get('clauses', {}), indent=2)
    })
    response = model.run_inference(prompt, temperature=TEMPERATURE, max_output_tokens=1024)
    print("Raw response:", response)
    result = extract_json(response)
    return result


async def sql_generation_agent(question: str, query_plan: dict, linked_schema: dict, model) -> str:
    """Agent 4: SQL Generation"""
    print('\n⚡ [SQL Agent] Generating SQL query...')

    prompt = render_prompt(BASE_DIR / 'prompts/generation.md', {
        "question": question,
        "query_plan": json.dumps(query_plan, indent=2),
        "linked_schema": json.dumps(linked_schema, indent=2)
    })

    print('Prompt:', prompt)
    
    response = model.run_inference(prompt, temperature=TEMPERATURE)
    
    print('  ✓ Generated SQL')
    return response


async def correction_plan_agent(question: str, incorrect_sql: str, error: str, linked_schema: dict, model) -> dict:
    """Agent 5: Correction Plan Agent"""
    print('\n🔍 [Correction Plan Agent] Analyzing error...')
    # Load resources
    with open(ERROR_TAXONOMY_PATH, 'r', encoding='utf-8') as f:
        error_taxonomy_raw = json.load(f)
    
    # Format error taxonomy to include instructions
    error_taxonomy_formatted = []
    for category, errors in error_taxonomy_raw.get("error_taxonomy", {}).items():
        for error_code, details in errors.items():
            if isinstance(details, dict):
                desc = details.get("description", "")
                inst = details.get("instruction", "")
                error_taxonomy_formatted.append(f"- [{category}] {error_code}: {desc}\n  FIX INSTRUCTION: {inst}")
            else:
                error_taxonomy_formatted.append(f"- [{category}] {error_code}: {details}")
    
    error_taxonomy_str = "\n".join(error_taxonomy_formatted)
    
    print("error:")
    print(error)
    print("end of error!")
    prompt = render_prompt(BASE_DIR / 'prompts/error-correction.md', {
        "error_taxonomy": error_taxonomy_str,
        "question": question,
        "incorrect_sql": incorrect_sql,
        "error": error,
        "linked_schema": json.dumps(linked_schema, indent=2)
    })

    response = model.run_inference(prompt, temperature=TEMPERATURE)
    result = extract_json(response)
    print('  ✓ Error categories:', result.get('error_categories', []))
    print(result)
    return result


async def correction_sql_agent(question: str, incorrect_sql: str, correction_plan: dict, linked_schema: dict, model) -> str:
    """Agent 6: Correction SQL Agent"""
    print('\n🔧 [Correction SQL Agent] Generating corrected SQL...')
    
    prompt = render_prompt(BASE_DIR / 'prompts/correction.md', {
        "question": question,
        "incorrect_sql": incorrect_sql,
        "correction_plan": json.dumps(correction_plan, indent=2),
        "linked_schema": json.dumps(linked_schema, indent=2)
    })

    response = model.run_inference(prompt, temperature=TEMPERATURE)
    
    print('  ✓ Generated corrected SQL')
    return response


async def sql_of_thought(question: str, sql_serve: SQLiteTool, model) -> None:
    """Main SQL-of-Thought Pipeline"""
    print('\n' + '=' * 80)
    print('🚀 SQL-of-Thought: Multi-agent Text-to-SQL')
    print('=' * 80)
    print('\n📝 Question:', question)
    
    try:
        # Step 1: Get database schema
        print('\n📥 Loading database schema...')
        schema = await build_complete_semantic_schema(sql_serve.conn)
        print('  ✓ Schema loaded:', len(schema.get('tables', {})), 'tables')

        # Step 2: Schema Linking
        linked_schema = await schema_linking_agent(question, schema, model)
        print("linked schema:", linked_schema)

        # Step 3: Subproblem Identification
        subproblems = await subproblem_agent(question, linked_schema, model)
        print("subproblems:", subproblems)
        
        # Step 4: Query Plan Generation
        query_plan = await query_plan_agent(question, linked_schema, subproblems, model)
        print("query plan:", query_plan)

        # Step 5: SQL Generation
        generated_sql = await sql_generation_agent(question, query_plan, linked_schema, model)
        print('\n📄 Generated SQL:\n', generated_sql)
        
        # Step 6: Execute and potentially correct
        attempt = 0
        success = False
        
        while attempt <= MAX_CORRECTION_ATTEMPTS and not success:
            if attempt > 0:
                print(f'\n🔄 Correction attempt {attempt}/{MAX_CORRECTION_ATTEMPTS}')
            
            print('\n⚙️  Executing SQL...')
            result = await sql_serve.execute_query(generated_sql)
            
            if result.get('success'):
                print('✅ Query executed successfully!')
                print(f"📊 Returned {result.get('row_count', 0)} rows in {result.get('execution_time_ms', 0)}ms")
                print("Question:", question)
                print('\n📋 Results (first 5 rows):')
                
                # Show first 5 rows
                results_to_show = result.get('result', [])[:5]
                print(json.dumps(results_to_show, indent=2, default=str))
                success = True
            else:
                print('❌ Query failed:', result.get('error'))
                
                if attempt < MAX_CORRECTION_ATTEMPTS:
                    # Enter correction loop
                    correction_plan = await correction_plan_agent(
                        question, generated_sql, result.get('error', ''), linked_schema, model
                    )
                    generated_sql = await correction_sql_agent(
                        question, generated_sql, correction_plan, linked_schema, model
                    )
                    print('\n📄 Corrected SQL:\n', generated_sql)
                else:
                    print('\n⚠️  Max correction attempts reached')
                
                attempt += 1
        
        print('\n' + '=' * 80)
        print('✅ SQL-of-Thought completed successfully!' if success else '❌ SQL-of-Thought failed')
        print('=' * 80 + '\n')
        if success:
            return generated_sql
        else: return None
                
    except Exception as error:
        print('\n❌ Pipeline error:', error)
        import traceback
        traceback.print_exc()
        return None

# Demo queries
DEMO_QUERIES = [
    'Which video has the highest number of actions per minute?',
]


if __name__ == '__main__':
    import asyncio
    from src.models.qwen import QwenModel
    # Run demo
    sql_serve = SQLiteTool(DB_PATH, None)
    model = QwenModel(model_name="Qwen/Qwen2.5-7B-Instruct")
    LIST_QUESTION = [
        "Which persons used a laptop during a lecture activity, and what are their actions?",
        "Which videos have talk time greater than or equal to write time?",
    ]
    for question in LIST_QUESTION:
        print("\n\n============================== New Question ==============================")
        print("Question:", question)
        sql = asyncio.run(sql_of_thought(question, sql_serve, model))