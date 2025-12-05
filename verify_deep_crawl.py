import unittest
from unittest.mock import patch, MagicMock
import sys
import os

# Add project root to path to ensure imports work
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from app.spider.extractor import smart_crawl
# We don't need the actual DB model, just a class that looks like it
class MockRule:
    def __init__(self, site_name, title_xpath, content_xpath, headers):
        self.site_name = site_name
        self.title_xpath = title_xpath
        self.content_xpath = content_xpath
        self.headers = headers

# Mock HTML content mimicking a Baijiahao article structure
# Note: I'm using a structure that is likely to be found or generic enough to test the logic.
MOCK_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Article</title>
</head>
<body>
    <div class="article-title">
        <h2>Deep Crawl Test Article Title</h2>
    </div>
    <div class="article-content">
        <p>This is the first paragraph of the content.</p>
        <p>This is the second paragraph.</p>
        <span>Extra info.</span>
    </div>
</body>
</html>
"""

class TestDeepCrawl(unittest.TestCase):
    def setUp(self):
        # Define a rule
        self.rule = MockRule(
            site_name="Baidu Test",
            title_xpath='//div[@class="article-title"]/h2/text()',
            content_xpath='//div[@class="article-content"]//text()',
            headers='{"User-Agent": "TestBot"}'
        )

    @patch('app.spider.extractor.requests.get')
    def test_rule_crawl(self, mock_get):
        # Setup mock response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.content = MOCK_HTML.encode('utf-8')
        mock_response.text = MOCK_HTML
        mock_response.apparent_encoding = 'utf-8'
        mock_get.return_value = mock_response

        url = "https://baijiahao.baidu.com/s?id=1802795758638881029"
        
        print(f"Testing Rule Extraction for: {url}")
        result = smart_crawl(url, self.rule)
        
        print(f"Result: {result}")
        
        self.assertTrue(result['success'])
        self.assertEqual(result['method'], 'rule')
        self.assertEqual(result['title'], "Deep Crawl Test Article Title")
        self.assertIn("first paragraph", result['content'])

if __name__ == '__main__':
    unittest.main()
