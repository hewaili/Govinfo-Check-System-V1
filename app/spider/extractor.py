import requests
from lxml import html
import json
import traceback
from .baidu import crawl_news_content as generic_crawl

def crawl_with_rule(url, rule):
    """
    Crawl content using a specific rule (XPath + Headers).
    Returns a dict: {'content': '...', 'title': '...', 'success': True/False, 'used_rule': True/False}
    """
    try:
        # 1. Prepare Headers
        headers = {}
        if rule and rule.headers:
            try:
                headers = json.loads(rule.headers)
            except:
                # Fallback if headers are bad
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
        else:
             headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }

        # 2. Request
        try:
            response = requests.get(url, headers=headers, timeout=10)
            # Auto detect encoding
            response.encoding = response.apparent_encoding
        except Exception as e:
            return {'success': False, 'error': f"Request failed: {str(e)}", 'used_rule': True}

        if response.status_code != 200:
             return {'success': False, 'error': f"Status code: {response.status_code}", 'used_rule': True}

        # 3. Parse with XPath
        tree = html.fromstring(response.content)
        
        title = ""
        content = ""
        
        # Title XPath
        if rule and rule.title_xpath:
            try:
                titles = tree.xpath(rule.title_xpath)
                if titles:
                    # Handle different return types (Element or String)
                    if isinstance(titles[0], str):
                         title = titles[0].strip()
                    else:
                         title = titles[0].text_content().strip()
            except Exception as e:
                print(f"Title XPath Error: {e}")

        # Content XPath
        if rule and rule.content_xpath:
            try:
                contents = tree.xpath(rule.content_xpath)
                if contents:
                    # Join multiple elements if necessary
                    content_parts = []
                    for c in contents:
                        if isinstance(c, str):
                            content_parts.append(c.strip())
                        else:
                            # Preserve some structure or just text? 
                            # Usually text_content() is enough, but sometimes we want paragraphs.
                            # Let's try to keep it simple: get text
                            content_parts.append(c.text_content().strip())
                    content = "\n\n".join(content_parts)
            except Exception as e:
                 print(f"Content XPath Error: {e}")
        
        # Check if we got something
        if title or content:
            return {
                'success': True, 
                'title': title, 
                'content': content, 
                'used_rule': True
            }
        else:
            # Rule failed to extract anything
            return {'success': False, 'error': "XPath matched nothing", 'used_rule': True}

    except Exception as e:
        return {'success': False, 'error': str(e), 'used_rule': True}

def smart_crawl(url, rule=None):
    """
    Try rule first, then fallback to generic.
    """
    result = {'content': '', 'title': '', 'success': False, 'method': 'none'}
    
    # 1. Try Rule
    if rule:
        rule_res = crawl_with_rule(url, rule)
        if rule_res['success']:
            result['content'] = rule_res.get('content', '')
            result['title'] = rule_res.get('title', '') # Optional update
            result['success'] = True
            result['method'] = 'rule'
            return result
            
    # 2. Fallback Generic
    print(f"Rule crawl failed or no rule for {url}, trying generic...")
    try:
        content = generic_crawl(url)
        if content and not content.startswith("Error"):
            result['content'] = content
            result['success'] = True
            result['method'] = 'generic'
    except Exception as e:
        print(f"Generic crawl failed: {e}")
        
    return result
