import google.generativeai as genai
import os

import logging

logger = logging.getLogger(__name__)

class GeminiModel():
    def __init__(self, model_name: str = "gemini-1.5-pro"):
        self.model_name = model_name
        self.device = "api"
        self._initialize_gemini_api_model()

    def _initialize_gemini_api_model(self):
        """
        Khởi tạo Gemini API (không load model offline).
        Xử lý import thư viện an toàn.
        """
        try:
            # 2. Kiểm tra API Key
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                raise ValueError("Missing GEMINI_API_KEY environment variable")

            logger.info("Initializing Gemini API...")

            # 3. Configure global API key
            genai.configure(api_key=api_key)

            # 4. Thiết lập Model Name
            # Ưu tiên lấy từ self.model_name nếu có, nếu không thì dùng default
            self.model_name = getattr(self, "model_name", "gemini-1.5-pro")

            # 5. Khởi tạo Model (Đổi tên self.client -> self.model cho đúng ngữ nghĩa)
            self.model = genai.GenerativeModel(self.model_name)

            # 6. Metadata
            self.device = "api"
            self._initialized = True

            logger.info(f"Gemini API initialized successfully (model={self.model_name})")

        except Exception as e:
            logger.error(
                f"Failed to initialize Gemini API: {e}",
                exc_info=True
            )
            raise

    def run_inference(self, user_prompt: str, temperature: float = 0.0, system_prompt: str = "You are an useful assistant") -> str:
        if not self._initialized:
            raise RuntimeError("Model not initialized")
        
        response = None
        prompt = f"""
        You have user's query in below:
        {user_prompt}
        And you also have the addition information in below:
        {system_prompt}
        """

        response = self.model.generate_content(
            prompt,
            generation_config={
                "temperature": temperature,
                "max_output_tokens": 1024,
            }
        )
        response = response.text
        
        return response