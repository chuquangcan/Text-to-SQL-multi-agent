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
from transformers import AutoTokenizer, AutoModelForCausalLM
import logging

logger = logging.getLogger(__name__)


class QwenModel():
    def __init__(self, model_name: str = "Qwen/Qwen-7B-Chat", device: str = "cuda"):
        self.model_name = model_name
        self.device = device
        self._initialized = False
        self._initialize_qwen_model()

    def _initialize_qwen_model(self):
        """Khởi tạo model Qwen với 8-bit quantization"""        
        try:
            logger.info(f"Đang tải model {self.model_name}... (có thể mất vài phút lần đầu)")
            
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                trust_remote_code=True,
                cache_dir=CACHE_PATH
            )
            
            if self.device == "cuda":
                try:
                    self.model = AutoModelForCausalLM.from_pretrained(
                        self.model_name,
                        device_map="auto",
                        load_in_8bit=True,
                        trust_remote_code=True,
                        cache_dir=CACHE_PATH
                    )
                except Exception as e:
                    logger.warning(f"Không thể load với 8-bit, thử load bình thường: {e}")
                    self.model = AutoModelForCausalLM.from_pretrained(
                        self.model_name,
                        device_map="auto",
                        trust_remote_code=True,
                        torch_dtype=torch.float16,
                        cache_dir=CACHE_PATH
                    )
            else:
                logger.warning("Chạy trên CPU - hiệu suất có thể chậm. Khuyến nghị dùng GPU.")
                self.model = AutoModelForCausalLM.from_pretrained(
                    self.model_name,
                    device_map="cpu",
                    trust_remote_code=True,
                    torch_dtype=torch.float32,
                    cache_dir=CACHE_PATH
                )
            
            self._initialized = True
            logger.info(f"Model đã được tải thành công trên {self.device}")
            
        except ImportError as e:
            logger.error(f"Thiếu dependencies: {e}. Vui lòng cài đặt: pip install transformers torch accelerate bitsandbytes")
            raise
        except Exception as e:
            logger.error(f"Lỗi khi khởi tạo model: {e}", exc_info=True)
            raise

    def run_inference(self, user_prompt: str, temperature: float = 0.0, max_output_tokens: int = 256, system_prompt: str = "You are an useful assistant") -> str: 
        response = None

        messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
            
        text = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True
        )
        
        model_inputs = self.tokenizer([text], return_tensors="pt").to(self.device)
        
        with torch.no_grad():
            generated_ids = self.model.generate(
                model_inputs.input_ids,
                max_new_tokens=max_output_tokens,
                temperature=temperature,
                do_sample=False,
                use_cache=True, 
                pad_token_id=self.tokenizer.eos_token_id
            )
        
        generated_ids = [
            output_ids[len(input_ids):] for input_ids, output_ids in zip(model_inputs.input_ids, generated_ids)
        ]
        response = self.tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]

        return response