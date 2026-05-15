import asyncio
from src.tools.sql_serve import SQLiteTool
from src.prompts.config_sql import SQL_DATABASE, SQL_SCHEMA, SYSTEM_PROMPT
from src.models.qwen import QwenModel
from evaluation.evaluation import evaluate_agent_system
import os

if __name__ == "__main__":
    sql_serve = SQLiteTool(SQL_DATABASE, SQL_SCHEMA)
    # Liệt kê bảng
    tables = sql_serve.list_tables()
    print("Tables in database:")
    for table in tables:
        print(f"- {table}")

    system_prompt = SYSTEM_PROMPT
    test_nlp_folder = "/mnt/banana/student/cqcan/video_question_answering/evaluation/NLP"
    test_answer_folder = "/mnt/banana/student/cqcan/video_question_answering/evaluation/SQL"

    model = QwenModel(model_name="Qwen/Qwen2.5-7B-Instruct")

    Sampler = {}
    # Sampler['Joins'] = [1, 4, 8, 9, 17]
    # Sampler['TemporalLogic'] = [1, 4, 9, 15, 18]
    # Sampler['BasicSyntax'] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
    # Sampler['Aggregation'] = [1, 4, 8, 9, 17]
    # Sampler['ExpertAnalysis'] = [1, 4, 5, 12, 16]

    output_path = f"/mnt/banana/student/cqcan/video_question_answering/evaluation_results_sql-of-thought.txt"
    for file in os.listdir(test_nlp_folder):
        file_name = file.split(".")[0][8:]
        print("Evaluating:", file_name)
        file_question_path = os.path.join(test_nlp_folder, file)
        result = asyncio.run(evaluate_agent_system(
            question_path=file_question_path,
            answer_path=os.path.join(test_answer_folder, f"inputSQL{file_name}.txt"),
            sql_serve=sql_serve,
            is_sampled=None,
            base_model = model
        ))

        with open(output_path, "a", encoding="utf-8") as f:
            f.write(f"Evaluation Results for {file_name}:\n")
            f.write(f"Evaluated: {result['evaluated']}\n")
            f.write(f"Correct: {result['correct']}\n")
            f.write(f"Wrong: {result['wrong']}\n")
            f.write(f"Accuracy: {result['accuracy']:.4f}\n\n")

            for d in result["details"]:
                f.write(f"ID: {d['id']}\n")
                f.write(f"Status: {d['status']}\n")
                f.write(f"Question: {d['question']}\n")
                f.write(f"Pred SQL: {d['pred_sql']}\n")
                f.write(f"GT SQL: {d['gt_sql']}\n")
                if d['pred_result'] is not None and d['gt_result'] is not None:
                    f.write(f"Pred Result: {d['pred_result'][:5]}\n")
                    f.write(f"GT Result: {d['gt_result'][:5]}\n")
                else:
                    f.write("Pred Result: None\n")
                    f.write("GT Result: None\n")
                f.write("-" * 40 + "\n")