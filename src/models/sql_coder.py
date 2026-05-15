import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
import argparse

class SQLCoder:
    def __init__(self, model_name="defog/sqlcoder-7b-2", prompt_file="/mnt/banana/student/cqcan/video_question_answering/models/prompt.md", metadata_file="/mnt/banana/student/cqcan/video_question_answering/models/database_schema_sqlite.sql"):
        self.tokenizer, self.model = self.get_tokenizer_model(model_name)
        self.prompt_file = prompt_file
        self.metadata_file = metadata_file
        self.pipe = pipeline(
            "text-generation",
            model=self.model,
            tokenizer=self.tokenizer,
            max_new_tokens=256,
            do_sample=False,
            return_full_text=False, # added return_full_text parameter to prevent splitting issues with prompt
            num_beams=1, # do beam search with 5 beams for high quality results
        )

    def generate_prompt(self, question):
        with open(self.prompt_file, "r") as f:
            prompt = f.read()
        
        with open(self.metadata_file, "r") as f:
            table_metadata_string = f.read()

        prompt = prompt.format(
            user_question=question, table_metadata_string=table_metadata_string
        )
        return prompt

    def get_tokenizer_model(self, model_name):
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            trust_remote_code=True,
            load_in_8bit=True, # Thêm dòng này
            device_map="auto",
            use_cache=True,
        )
        return tokenizer, model

    def run_inference(self, question):
        prompt = self.generate_prompt(question)
        
        # make sure the model stops generating at triple ticks
        # eos_token_id = self.tokenizer.convert_tokens_to_ids(["```"])[0]
        eos_token_id = self.tokenizer.eos_token_id
        generated_query = (
            self.pipe(
                prompt,
                num_return_sequences=1,
                eos_token_id=eos_token_id,
                pad_token_id=eos_token_id,
            )[0]["generated_text"]
            .split(";")[0]
            .split("```")[0]
            .strip()
            + ";"
        )
        return generated_query
