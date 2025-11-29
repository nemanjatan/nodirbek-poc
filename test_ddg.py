from duckduckgo_search import DDGS
import json

def test_ddg():
    results = DDGS().text("need to ship my car site:reddit.com", max_results=5, backend="lite")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    test_ddg()
