"""
JSON Extractor Utility
Extracts JSON objects from LLM responses that may contain natural language text
"""

import json
import re
from typing import Any, Optional, Dict, List


def extract_json(text: str, strict: bool = False) -> Optional[Dict[str, Any]]:
    """
    Extract JSON object from text that may contain natural language
    
    Args:
        text: Text containing JSON (possibly with markdown, comments, etc.)
        strict: If True, only return valid JSON. If False, try to fix common issues
        
    Returns:
        Parsed JSON object or None if extraction fails
    """
    if not text or not isinstance(text, str):
        return None
    
    # Strategy 1: Try to parse the entire text as JSON first
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    
    # Strategy 2: Extract JSON from markdown code blocks
    # Match ```json ... ``` or ``` ... ```
    code_block_patterns = [
        r'```json\s*\n(.*?)\n```',
        r'```\s*\n(.*?)\n```',
        r'```json(.*?)```',
        r'```(.*?)```',
    ]
    
    for pattern in code_block_patterns:
        matches = re.findall(pattern, text, re.DOTALL)
        for match in matches:
            try:
                return json.loads(match.strip())
            except json.JSONDecodeError:
                continue
    
    # Strategy 3: Find JSON object boundaries { ... }
    # Look for the first { and last } to extract potential JSON
    brace_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
    matches = re.findall(brace_pattern, text, re.DOTALL)
    
    # Try each match from longest to shortest
    matches.sort(key=len, reverse=True)
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue
    
    # Strategy 4: Find JSON array boundaries [ ... ]
    array_pattern = r'\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\]'
    matches = re.findall(array_pattern, text, re.DOTALL)
    
    matches.sort(key=len, reverse=True)
    for match in matches:
        try:
            parsed = json.loads(match.strip())
            # Wrap array in object if needed
            if isinstance(parsed, list):
                return {"data": parsed}
            return parsed
        except json.JSONDecodeError:
            continue
    
    # Strategy 5: Try to fix common JSON formatting issues (if not strict mode)
    if not strict:
        cleaned = clean_json_text(text)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass
    
    return None


def clean_json_text(text: str) -> str:
    """
    Clean up common JSON formatting issues in LLM responses
    
    Args:
        text: Raw text containing malformed JSON
        
    Returns:
        Cleaned text that may be valid JSON
    """
    # Remove common prefixes/suffixes
    text = text.strip()
    
    # Remove markdown code block markers
    text = re.sub(r'```json\s*', '', text)
    text = re.sub(r'```\s*', '', text)
    
    # Remove common LLM preambles
    preambles = [
        r'^Here is the JSON.*?:\s*',
        r'^Here\'s the JSON.*?:\s*',
        r'^The JSON (output|result|response) is.*?:\s*',
        r'^JSON:\s*',
    ]
    for pattern in preambles:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE | re.MULTILINE)
    
    # Find the actual JSON content
    start_idx = text.find('{')
    if start_idx == -1:
        start_idx = text.find('[')
    
    if start_idx != -1:
        # Find matching closing brace/bracket
        if text[start_idx] == '{':
            end_char = '}'
        else:
            end_char = ']'
        
        depth = 0
        for i in range(start_idx, len(text)):
            if text[i] in '{[':
                depth += 1
            elif text[i] in '}]':
                depth -= 1
                if depth == 0:
                    text = text[start_idx:i+1]
                    break
    
    # Fix common JSON issues
    # Replace single quotes with double quotes (but not in strings)
    # This is a simplified approach
    text = text.replace("'", '"')
    
    # Remove trailing commas before closing braces/brackets
    text = re.sub(r',(\s*[}\]])', r'\1', text)
    
    return text.strip()


def extract_all_json(text: str) -> List[Dict[str, Any]]:
    """
    Extract all JSON objects from text
    
    Args:
        text: Text containing multiple JSON objects
        
    Returns:
        List of all parsed JSON objects found
    """
    results = []
    
    # Find all potential JSON objects
    brace_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
    matches = re.findall(brace_pattern, text, re.DOTALL)
    
    for match in matches:
        try:
            obj = json.loads(match.strip())
            results.append(obj)
        except json.JSONDecodeError:
            continue
    
    return results


def safe_json_parse(text: str, default: Any = None) -> Any:
    """
    Safely parse JSON with fallback to default value
    
    Args:
        text: Text to parse
        default: Default value to return if parsing fails
        
    Returns:
        Parsed JSON or default value
    """
    try:
        return extract_json(text) or default
    except Exception:
        return default


# Test examples
if __name__ == '__main__':
    print("=" * 80)
    print("JSON Extractor Tests")
    print("=" * 80)
    
    # Test 1: JSON in markdown code block
    test1 = """
    Here is the JSON output:
    
    ```json
    {
        "name": "John Doe",
        "age": 30,
        "city": "New York"
    }
    ```
    
    This is the result from the analysis.
    """
    print("\n📝 Test 1: JSON in markdown code block")
    result1 = extract_json(test1)
    print(f"✓ Extracted: {result1}")
    
    # Test 2: JSON mixed with natural language
    test2 = """
    Based on your question, I've analyzed the data and here's what I found:
    
    {"tables": ["customers", "orders"], "columns": {"customers": ["id", "name"], "orders": ["id", "customer_id", "total"]}, "reasoning": "The query needs to join customers and orders tables"}
    
    Hope this helps!
    """
    print("\n📝 Test 2: JSON mixed with natural language")
    result2 = extract_json(test2)
    print(f"✓ Extracted: {result2}")
    
    # Test 3: JSON with comments and extra text
    test3 = """
    The query plan is as follows:
    
    ```
    {
        "steps": [
            {"step": 1, "action": "SELECT columns"},
            {"step": 2, "action": "JOIN tables"}
        ],
        "estimated_rows": 100
    }
    ```
    
    Let me know if you need any clarification.
    """
    print("\n📝 Test 3: JSON with extra text")
    result3 = extract_json(test3)
    print(f"✓ Extracted: {result3}")
    
    # Test 4: Malformed JSON (single quotes)
    test4 = """
    {'name': 'Jane', 'age': 25, 'active': True}
    """
    print("\n📝 Test 4: Malformed JSON (single quotes)")
    result4 = extract_json(test4)
    print(f"✓ Extracted: {result4}")
    
    # Test 5: Multiple JSON objects
    test5 = """
    First result: {"id": 1, "value": "A"}
    Second result: {"id": 2, "value": "B"}
    """
    print("\n📝 Test 5: Multiple JSON objects")
    result5 = extract_all_json(test5)
    print(f"✓ Extracted {len(result5)} objects: {result5}")
    
    # Test 6: JSON array
    test6 = """
    Here are the results:
    [
        {"name": "Alice", "score": 95},
        {"name": "Bob", "score": 87}
    ]
    """
    print("\n📝 Test 6: JSON array")
    result6 = extract_json(test6)
    print(f"✓ Extracted: {result6}")
    
    # Test 7: No JSON present
    test7 = "This is just plain text without any JSON"
    print("\n📝 Test 7: No JSON present")
    result7 = extract_json(test7)
    print(f"✓ Extracted: {result7}")
    
    # Test 8: Nested JSON
    test8 = """
    ```json
    {
        "query": {
            "select": ["name", "age"],
            "from": "users",
            "where": {
                "age": {"gt": 18}
            }
        },
        "metadata": {
            "timestamp": "2024-01-01",
            "user": "admin"
        }
    }
    ```
    """
    print("\n📝 Test 8: Nested JSON")
    result8 = extract_json(test8)
    print(f"✓ Extracted: {json.dumps(result8, indent=2)}")
    
    print("\n" + "=" * 80)
    print("✅ All tests completed!")
    print("=" * 80)