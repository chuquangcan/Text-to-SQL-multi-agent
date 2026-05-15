import asyncio
import re
from typing import List, Dict, Optional
import random

from src.agents import sql_of_thought

def sample_indices(
    total: int,
    n_samples: Optional[int] = None,
    seed: Optional[int] = None
) -> List[int]:
    """
    Sample indices từ [1..total]

    Args:
        total: tổng số câu
        n_samples: số câu muốn sample (None hoặc >= total → lấy hết)
        seed: random seed (để reproducible)

    Returns:
        List[int]: danh sách index (1-based)
    """
    indices = list(range(1, total + 1))

    if n_samples is None or n_samples >= total:
        return indices

    if seed is not None:
        random.seed(seed)

    return sorted(random.sample(indices, n_samples))


def parse_answer_file(answer_path: str) -> Dict[int, str]:
    """
    Parse answer.txt thành:
    {
        1: "SELECT ...;",
        2: "SELECT ...;",
        ...
    }
    """
    answers = {}
    current_sql = []
    idx = 1

    with open(answer_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()

            # Gặp dòng trống → kết thúc 1 SQL
            if not line:
                if current_sql:
                    answers[idx] = " ".join(current_sql)
                    idx += 1
                    current_sql = []
                continue

            current_sql.append(line)

        # SQL cuối file (nếu không có dòng trống)
        if current_sql:
            answers[idx] = " ".join(current_sql)

    return answers


def normalize_result(result):
    if result is None:
        return []

    norm = []
    for row in result:
        if isinstance(row, (list, tuple)):
            norm.append(tuple(str(x).strip() for x in row))
        else:
            norm.append(str(row).strip())

    return sorted(norm)


def add_limit(sql: str, limit: int = 1000) -> str:
    if sql is None:
        return sql
    sql_lower = sql.lower()
    if "limit" in sql_lower:
        return sql
    return sql.rstrip(";") + f" LIMIT {limit};"


def evaluate_single_system(
    question_path: str,
    answer_path: str,
    nlp_converter,
    system_prompt, 
    sql_serve,
    n_samples=None,
    sample_seed=None,
    is_sampled=None
):
    # Load questions
    with open(question_path, "r", encoding="utf-8") as f:
        questions = [q.strip() for q in f if q.strip()]

    gt_sqls = parse_answer_file(answer_path)

    total_questions = min(len(questions), len(gt_sqls))
    if is_sampled is None:
        sampled_ids = sample_indices(
            total=total_questions,
            n_samples=n_samples,
            seed=sample_seed
        )
    else:
        sampled_ids = is_sampled

    print(f"[INFO] Evaluating {len(sampled_ids)} / {total_questions} questions")
    print(f"[INFO] Sampled IDs: {sampled_ids}")

    correct = 0
    wrong = 0
    details = []

    for idx in sampled_ids:
        question = questions[idx - 1]
        gt_sql = gt_sqls.get(idx)

        if gt_sql is None:
            continue

        print("=" * 60)
        print("Question ID:", idx)
        print("Question:", question)

        # ---- PRED ----
        raw_answer, pred_sql, is_valid = nlp_converter.generate(
            user_prompt=question,
            system_prompt=system_prompt
        )

        print("Predicted SQL:", pred_sql)
        safe_pred_sql = add_limit(pred_sql, limit=100)
        safe_gt_sql   = add_limit(gt_sql, limit=100)
        try:
            pred_result = sql_serve.execute_query(safe_pred_sql, None)
            print("Predicted Result:", pred_result[:5])
        except Exception as e:
            pred_result = None
            print("Pred SQL error:", e)

        # ---- GT ----
        try:
            gt_result = sql_serve.execute_query(safe_gt_sql, None)
            print("Ground Truth Result:", gt_result[:5])
        except Exception as e:
            gt_result = None
            print("GT SQL error:", e)

        # ---- COMPARE ----
        if pred_result is None or gt_result is None:
            status = "WRONG"
            wrong += 1
        elif normalize_result(pred_result) == normalize_result(gt_result):
            status = "CORRECT"
            correct += 1
        else:
            status = "WRONG"
            wrong += 1

        details.append({
            "id": idx,
            "status": status,
            "question": question,
            "pred_sql": pred_sql,
            "gt_sql": gt_sql,
            "pred_result": pred_result,
            "gt_result": gt_result
        })

    return {
        "evaluated": len(sampled_ids),
        "correct": correct,
        "wrong": wrong,
        "accuracy": correct / max(1, correct + wrong),
        "details": details
    }

async def evaluate_agent_system(
    question_path: str,
    answer_path: str,
    sql_serve,
    n_samples=None,
    sample_seed=None,
    is_sampled=None,
    base_model=None
):
    # Load questions
    with open(question_path, "r", encoding="utf-8") as f:
        questions = [q.strip() for q in f if q.strip()]

    gt_sqls = parse_answer_file(answer_path)

    total_questions = min(len(questions), len(gt_sqls))
    if is_sampled is None:
        sampled_ids = sample_indices(
            total=total_questions,
            n_samples=n_samples,
            seed=sample_seed
        )
    else:
        sampled_ids = is_sampled

    print(f"[INFO] Evaluating {len(sampled_ids)} / {total_questions} questions")
    print(f"[INFO] Sampled IDs: {sampled_ids}")

    correct = 0
    wrong = 0
    details = []

    for idx in sampled_ids:
        question = questions[idx - 1]
        gt_sql = gt_sqls.get(idx)

        if gt_sql is None:
            continue

        print("=" * 60)
        print("Question ID:", idx)
        print("Question:", question)

        pred_sql = await sql_of_thought(question, sql_serve, base_model) 
        
        print("Predicted SQL:", pred_sql)
        safe_pred_sql = add_limit(pred_sql, limit=100)
        safe_gt_sql   = add_limit(gt_sql, limit=100)

        # ---- PRED ----
        pred_respone = await sql_serve.execute_query(safe_pred_sql, None)
        pred_result = pred_respone["result"]
        status = pred_respone["success"]
        if not status:
            pred_result = None
            print("Pred SQL error:", pred_respone["error"])
        else:
            print("Predicted Result:", pred_result[:5])


        # ---- GT ----

        gt_respone = await sql_serve.execute_query(safe_gt_sql, None)
        gt_result = gt_respone["result"]
        status = gt_respone["success"]
        if not status:
            gt_result = None
            print("GT SQL error:", gt_respone["error"])
        else:
            print("Ground Truth Result:", gt_result[:5])
        

        # ---- COMPARE ----
        if pred_result is None or gt_result is None:
            status = "WRONG"
            wrong += 1
        elif normalize_result(pred_result) == normalize_result(gt_result):
            status = "CORRECT"
            correct += 1
        else:
            status = "WRONG"
            wrong += 1

        details.append({
            "id": idx,
            "status": status,
            "question": question,
            "pred_sql": pred_sql,
            "gt_sql": gt_sql,
            "pred_result": pred_result,
            "gt_result": gt_result
        })

    return {
        "evaluated": len(sampled_ids),
        "correct": correct,
        "wrong": wrong,
        "accuracy": correct / max(1, correct + wrong),
        "details": details
    }
