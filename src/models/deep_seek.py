from transformers import AutoTokenizer, AutoModelForCausalLM
import torch

class DeepSeekModel:
    def __init__(self, model_path = 'deepseek-ai/deepseek-coder-6.7b-instruct'):
        self.model_path = model_path
        self.model = None
        self.tokenizer = None
        # Initialize the model here (pseudo-code)
        self.model, self.tokenizer = self._init_load_model(model_path)
    
    def _init_load_model(self, model_path):
        tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        model = AutoModelForCausalLM.from_pretrained(model_path, trust_remote_code=True, load_in_8bit=True, 
            device_map="auto",)
        return model, tokenizer

    def answer_question(self, system_prompt, user_prompt):
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        inputs = self.tokenizer.apply_chat_template(messages, add_generation_prompt=True, return_tensors="pt").to(self.model.device)
        # tokenizer.eos_token_id is the id of <|EOT|> token
        outputs = self.model.generate(inputs, max_new_tokens=256, do_sample=False, top_k=1, top_p=0.01, num_return_sequences=1, eos_token_id=self.tokenizer.eos_token_id)
        return self.tokenizer.decode(outputs[0][len(inputs[0]):], skip_special_tokens=True)