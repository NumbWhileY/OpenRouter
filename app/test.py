#nvidia/nemotron-3-super-120b-a12b:free

import requests
import json
import gzip
import brotli
from typing import Optional

BASE_URL = "http://localhost:8000"
ADMIN_SECRET = "your-admin-secret"

def get_admin_token() -> Optional[str]:
    try:
        response = requests.post(
            f"{BASE_URL}/keys/admin-token",
            headers={"admin-secret": ADMIN_SECRET}
        )
        
        if response.status_code == 200:
            return response.json()["access_token"]
        else:
            print(f"Error getting admin token: {response.status_code}")
            print(response.text)
            return None
    except Exception as e:
        print(f"Exception: {e}")
        return None

def create_api_key(admin_token: str) -> Optional[str]:
    try:
        response = requests.post(
            f"{BASE_URL}/keys/create",
            headers={
                "Authorization": f"Bearer {admin_token}",
                "Content-Type": "application/json"
            },
            json={
                "name": "Test App",
                "email": "test@example.com",
                "usage_limit": 1000,
                "expires_in_days": 30
            }
        )
        
        if response.status_code == 200:
            return response.json()["key"]
        else:
            print(f"Error creating API key: {response.status_code}")
            print(response.text)
            return None
    except Exception as e:
        print(f"Exception: {e}")
        return None

def test_chat_completion_direct(api_key: str):
    
    url = f"{BASE_URL}/v1/chat/completions"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Accept-Encoding": "identity"  # Отключаем сжатие на клиенте
    }
    
    data = {
        "model": "openrouter/hunter-alpha",
        "messages": [
            {"role": "user", "content": "Say hello in French"}
        ]
    }
    
    try:
        session = requests.Session()
        session.headers.update(headers)
        
        
        response = session.post(url, json=data)
        
        print(f"\n=== Response Details ===")
        print(f"Status Code: {response.status_code}")
        print(f"Headers: {dict(response.headers)}")
        
        content_encoding = response.headers.get('content-encoding', 'none')
        print(f"Content-Encoding: {content_encoding}")
        
        if response.status_code == 200:
         
            raw_data = response.content
            print(f"Raw data size: {len(raw_data)} bytes")
            
            
            try:
                if content_encoding == 'gzip':
                    print("Decoding gzip...")
                    decoded_data = gzip.decompress(raw_data)
                elif content_encoding == 'br':
                    print("Decoding brotli...")
                    decoded_data = brotli.decompress(raw_data)
                else:
                    decoded_data = raw_data
                
                # Парсим JSON
                result = json.loads(decoded_data)
                print("\n✅ Success! Response:")
                print(json.dumps(result, indent=2, ensure_ascii=False))
                
                if 'choices' in result and len(result['choices']) > 0:
                    message = result['choices'][0]['message']['content']
                    print(f"\nMessage: {message}")
                    
            except Exception as e:
                print(f"\n❌ Decoding error: {e}")
                print(f"First 200 bytes of raw data: {raw_data[:200]}")
        else:
            print(f"Error response: {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"Request Exception: {e}")


def get_models(api_key: str) -> Optional[str]:
    try:
        response = requests.get(
            f"{BASE_URL}/keys/list",
            headers={"Authorization": f"Bearer {api_key}"}  # Исправлено: пробел после Bearer
        )
        
        if response.status_code == 200:
            # Для /keys/list возвращается список ключей, а не access_token
            return response.json()  # Возвращаем весь ответ
        else:
            print(f"Error getting models: {response.status_code}")
            print(response.text)
            return None
    except Exception as e:
        print(f"Exception: {e}")
        return None

def main():
    print("=== OpenRouter Proxy API Test ===\n")
    
    # Шаг 1: Получаем админ токен
    print("1. Getting admin token...")
    admin_token = get_admin_token()
    if not admin_token:
        print("Failed to get admin token")
        return
    
    print(f"✓ Admin token obtained")
    
    # Шаг 2: Создаем API ключ
    print("\n2. Creating API key...")
    api_key = create_api_key(admin_token)
    if not api_key:
        print("Failed to create API key")
        return
    
    print(f"✓ API key created: {api_key}")

    print("Get models")
    get_models(api_key)
    
    # Шаг 3: Тестируем chat completion
    print("\n3. Testing chat completion...")
    test_chat_completion_direct(api_key)
    
    # Шаг 4: Показываем curl команду

if __name__ == "__main__":
    main()