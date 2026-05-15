import os

# Ép hệ thống nhận diện đường dẫn cache ngay lập tức
CACHE_PATH = "/mnt/banana/student/cqcan/video_question_answering/cache_huggingface"
os.makedirs(CACHE_PATH, exist_ok=True)

# Ghi đè tất cả các biến liên quan đến đường dẫn tạm và cache
os.environ['HF_HOME'] = CACHE_PATH
os.environ['HF_HUB_CACHE'] = CACHE_PATH
os.environ['TRANSFORMERS_CACHE'] = CACHE_PATH
os.environ['TMPDIR'] = CACHE_PATH  # QUAN TRỌNG: Ép file tạm không vào /tmp
os.environ['TEMP'] = CACHE_PATH
os.environ['TMP'] = CACHE_PATH

# BƯỚC 2: Sau khi đã set môi trường xong mới import các thư viện AI
import torch
import logging
from transformers import AutoTokenizer, AutoModelForCausalLM
from openai import OpenAI
import re
from typing import Optional
from models.qwen import QwenModel
from models.gemini import GeminiModel
from models.sql_coder import SQLCoder
from models.natural_sql import NaturalSQLModel
from models.deep_seek import DeepSeekModel

logger = logging.getLogger(__name__)

class NLPConverterAgents():
    def __init__(self, model_type, model_path):      
        print(f"Initializing NLP to SQL model: type={model_type}, path={model_path}")  
        self.model_name = model_path
        self.model_type = model_type
        self.model = None
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if model_type == "QWEN":
            self.model = QwenModel(model_name=model_path, device=self.device)
        elif model_type == "GEMINI":
            self.model = GeminiModel(model_name=model_path)
        elif model_type == "SQLCODER":
            self.model = SQLCoder(model_name=model_path)
        elif model_type == "NATURALSQL":
            self.model = NaturalSQLModel(model_name=model_path)
        elif model_type == "DEEPSEEK":
            self.model = DeepSeekModel(model_path=model_path)
        else:
            print("Wrong model_type, try QWEN, GEMINI, or SQLCODER")
        print("Model initialized successfully.")


    def generate(self, user_prompt: str, temperature: float = 0.0, system_prompt: str = "You are an useful assistant") -> str:  
        response = None
        if self.model_type == "GEMINI":
            response = self.model.run_inference(
                user_prompt=user_prompt,
                temperature=temperature,
                system_prompt=system_prompt
            )

        elif self.model_type == "SQLCODER":
            response = self.model.run_inference(
                question=user_prompt
            )

        elif self.model_type == "QWEN":
            response = self.model.run_inference(
                user_prompt=user_prompt,
                temperature=temperature,
                system_prompt=system_prompt
            )
        elif self.model_type == "NATURALSQL":
            response = self.model.run_inference(
                question=user_prompt
            )
        elif self.model_type == "DEEPSEEK":
            response = self.model.answer_question(
                system_prompt=system_prompt,
                user_prompt=user_prompt
            )

        return response


if __name__ == "__main__":
    model_type = "SQLCODER"
    model_path = "defog/sqlcoder-7b-2"
    nlp_sql_converter = NLPConverterAgents(model_type=model_type, model_path=model_path)
    user_prompt = "For each video, how many people are there for each role?"
    response, sql, valid = nlp_sql_converter.generate(user_prompt=user_prompt)
    print("Response:", response)
    print("Extracted SQL:", sql)
    print("Is SQL valid?", valid)