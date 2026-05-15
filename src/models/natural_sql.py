import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

class NaturalSQLModel:
    def __init__(self, model_name="chatdb/natural-sql-7b", prompt_file="/mnt/banana/student/cqcan/video_question_answering/models/prompt.md", metadata_file="/mnt/banana/student/cqcan/video_question_answering/models/database_schema_sqlite.sql"):
        self.tokenizer, self.model = self.load_model(model_name)
        self.prompt_file = prompt_file
        self.metadata_file = metadata_file

    def generate_prompt(self, question):
        with open(self.prompt_file, "r") as f:
            prompt = f.read()
        
        with open(self.metadata_file, "r") as f:
            table_metadata_string = f.read()

        prompt = prompt.format(
            user_question=question, table_metadata_string=table_metadata_string
        )
        return prompt

    def load_model(self, model_name):
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            device_map="auto",
            load_in_8bit=True, # Thêm dòng này
        )
        return tokenizer, model

    def run_inference(self, question):
        prompt = self.generate_prompt(question)
        inputs = self.tokenizer(prompt, return_tensors="pt").to("cuda")
        with torch.no_grad():
            generated_ids = self.model.generate(
                **inputs,
                num_return_sequences=1,
                eos_token_id=100001,
                pad_token_id=100001,
                max_new_tokens=256,
                do_sample=False,
                num_beams=1,
            )

        outputs = self.tokenizer.batch_decode(generated_ids, skip_special_tokens=True)
        return outputs[0].split("```sql")[-1]
