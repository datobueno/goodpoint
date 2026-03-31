"""
Phi-4 Service - Genera queries de búsqueda usando Microsoft Phi-4 via Hugging Face
PRD-0905: arXiv Related Articles
"""
import os
import requests
from typing import List, Optional
import logging

logger = logging.getLogger(__name__)

# Hugging Face API configuration (updated to new router URL)
HF_API_URL = "https://router.huggingface.co/hf-inference/models/microsoft/phi-4"
HF_TOKEN = os.getenv("HUGGING_FACE", "")


class Phi4Service:
    """Servicio para generar queries de búsqueda académica usando Phi-4"""
    
    def __init__(self):
        self.api_url = HF_API_URL
        self.headers = {"Authorization": f"Bearer {HF_TOKEN}"}
        
    def generate_search_query(self, texts: List[str], max_keywords: int = 5) -> str:
        """
        Genera una query optimizada para arXiv basada en los textos de highlights.
        
        Args:
            texts: Lista de textos de highlights
            max_keywords: Número máximo de keywords a generar
            
        Returns:
            Query string optimizada para arXiv API
        """
        if not texts:
            return ""

        if not HF_TOKEN:
            logger.info("[Phi4] Missing HUGGING_FACE token, using fallback extraction")
            return self._fallback_extraction(texts)
            
        # Concatenar textos
        combined_text = " ".join(texts)[:2000]  # Limitar a 2000 chars para el modelo
        
        # Prompt para extraer keywords académicos
        prompt = f"""<|user|>
Extract {max_keywords} academic search keywords from the following text. 
Return ONLY the keywords separated by spaces, no explanations, no numbering.
Focus on technical terms, concepts, and academic topics.

Text: {combined_text}
<|end|>
<|assistant|>"""

        try:
            response = requests.post(
                self.api_url,
                headers=self.headers,
                json={
                    "inputs": prompt,
                    "parameters": {
                        "max_new_tokens": 50,
                        "temperature": 0.3,
                        "return_full_text": False
                    }
                },
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                if isinstance(result, list) and len(result) > 0:
                    generated = result[0].get("generated_text", "").strip()
                    # Limpiar la respuesta
                    keywords = self._clean_keywords(generated)
                    logger.info(f"[Phi4] Generated keywords: {keywords}")
                    return keywords
                    
            elif response.status_code == 503:
                # Modelo cargando, usar fallback
                logger.warning("[Phi4] Model loading, using fallback extraction")
                return self._fallback_extraction(texts)
                
            else:
                logger.error(f"[Phi4] API error: {response.status_code} - {response.text}")
                return self._fallback_extraction(texts)
                
        except requests.Timeout:
            logger.error("[Phi4] Request timeout, using fallback")
            return self._fallback_extraction(texts)
        except Exception as e:
            logger.error(f"[Phi4] Error: {e}")
            return self._fallback_extraction(texts)
            
    def _clean_keywords(self, text: str) -> str:
        """Limpia y normaliza los keywords generados"""
        # Remover caracteres especiales y números al inicio
        import re
        text = re.sub(r'^[\d\.\-\*\s]+', '', text)
        text = re.sub(r'\n+', ' ', text)
        # Tomar solo las primeras palabras relevantes
        words = text.split()[:10]
        return " ".join(words)
        
    def _fallback_extraction(self, texts: List[str]) -> str:
        """Extracción simple de keywords sin IA (fallback)"""
        import re
        combined = " ".join(texts).lower()
        # Remover stopwords comunes
        stopwords = {'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 
                     'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
                     'would', 'could', 'should', 'may', 'might', 'must', 'shall',
                     'can', 'of', 'to', 'in', 'for', 'on', 'with', 'at', 'by',
                     'from', 'as', 'into', 'through', 'during', 'before', 'after',
                     'above', 'below', 'between', 'under', 'again', 'further',
                     'then', 'once', 'here', 'there', 'when', 'where', 'why',
                     'how', 'all', 'each', 'few', 'more', 'most', 'other', 'some',
                     'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so',
                     'than', 'too', 'very', 'just', 'and', 'but', 'if', 'or',
                     'because', 'until', 'while', 'this', 'that', 'these', 'those'}
        
        # Extraer palabras significativas
        words = re.findall(r'\b[a-z]{4,}\b', combined)
        keywords = [w for w in words if w not in stopwords]
        
        # Contar frecuencias y tomar las más comunes
        from collections import Counter
        word_counts = Counter(keywords)
        top_keywords = [word for word, _ in word_counts.most_common(5)]
        
        return " ".join(top_keywords)


# Singleton instance
phi4_service = Phi4Service()
