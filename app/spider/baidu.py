import requests
from bs4 import BeautifulSoup
from urllib.parse import quote
import time
import random

import math
import datetime

def crawl_baidu_news(keyword, max_count=50):
    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    encoded_keyword = quote(keyword)
    results = []
    seen_urls = set()
    
    # 百度新闻每页大约10条
    max_pages = math.ceil(max_count / 10)
    
    count = 0
    
    for page in range(max_pages):
        # 如果已经收集够了，提前退出
        if count >= max_count:
            break
            
        pn = page * 10
        url = f"https://www.baidu.com/s?rtt=1&bsst=1&cl=2&tn=news&rsv_dl=ns_pc&word={encoded_keyword}&pn={pn}"
        
        try:
            yield {'type': 'progress', 'message': f'正在抓取第 {page + 1}/{max_pages} 页...'}
            print(f"Crawling page {page + 1}/{max_pages} (Target: {max_count})...")
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 百度新闻通常包含在 class 为 result-op c-container xpath-log new-pmd 的 div 中
            # 但具体 class 可能会变，这里尝试使用比较宽泛的选择器
            news_items = soup.select('.result-op.c-container')
            
            if not news_items:
                 # 尝试更宽泛的选择器，适应不同的页面结构
                news_items = soup.select('div[class*="result-op"]')

            if not news_items:
                yield {'type': 'progress', 'message': f'第 {page + 1} 页未发现新闻，停止抓取。'}
                print(f"No news items found on page {page + 1}")
                break

            for item in news_items:
                # 如果已经收集够了，提前退出
                if count >= max_count:
                    break

                news_data = {
                    "title": "",
                    "summary": "",
                    "cover": "",
                    "url": "",
                    "source": "",
                    "crawl_time": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }
                
                # 标题和链接
                # 尝试多种选择器
                title_element = item.select_one('.news-title_1YtI1 a')
                if not title_element:
                    title_element = item.select_one('h3 a')
                if not title_element:
                     title_element = item.select_one('a[aria-label*="标题"]')

                if title_element:
                    news_data['title'] = title_element.get_text(strip=True)
                    news_data['url'] = title_element.get('href')
                
                # 来源
                source_element = item.select_one('.c-color-gray.c-font-normal')
                if not source_element:
                    source_element = item.select_one('.news-source')
                if not source_element:
                    source_element = item.select_one('div[class*="news-source"] .c-color-gray')
                if not source_element:
                    source_element = item.select_one('span[aria-label^="新闻来源："]')
                
                if source_element:
                    source_text = source_element.get_text(strip=True)
                    # 如果获取的是 aria-label 的内容，可能需要处理
                    if not source_text and source_element.has_attr('aria-label'):
                        source_text = source_element['aria-label'].replace('新闻来源：', '')
                    news_data['source'] = source_text
                else:
                    news_data['source'] = '未知来源'

                # 概要
                summary_element = item.select_one('.c-font-normal.c-color-text')
                if not summary_element:
                     summary_element = item.select_one('.news-content_10jX_') # 新样式
                
                if summary_element:
                    news_data['summary'] = summary_element.get_text(strip=True)
                    
                # 封面图片
                img_element = item.select_one('.c-img img')
                if not img_element:
                     img_element = item.select_one('.news-img_3Nn5Q img') # 新样式

                if img_element:
                    news_data['cover'] = img_element.get('src')
                
                if news_data['title'] and news_data['url']:
                    if news_data['url'] not in seen_urls:
                        seen_urls.add(news_data['url'])
                        # results.append(news_data)
                        count += 1
                        yield {'type': 'data', 'data': news_data}
            
            # 随机延迟，防止被封
            time.sleep(random.uniform(1, 2))
            
        except Exception as e:
            yield {'type': 'error', 'message': f'抓取第 {page + 1} 页时出错: {e}'}
            print(f"Error crawling baidu news on page {page + 1}: {e}")
            continue
            
    yield {'type': 'done', 'count': count}

def crawl_news_content(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        response = requests.get(url, headers=headers, timeout=10)
        # Detect encoding
        if response.encoding == 'ISO-8859-1':
             response.encoding = response.apparent_encoding
             
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
            
        # Strategy: Get all text from paragraphs
        paragraphs = soup.find_all('p')
        content = ""
        for p in paragraphs:
            text = p.get_text(strip=True)
            if len(text) > 10: # Filter out very short texts
                content += text + "\n\n"
                
        if not content:
             # Fallback: just get text from body
             content = soup.get_text(separator='\n', strip=True)
             
        return content.strip()
        
    except Exception as e:
        return f"Error fetching content: {str(e)}"

if __name__ == "__main__":
    # 测试代码
    keyword = "西昌"
    # 注意：现在的 crawl_baidu_news 是一个生成器，需要迭代获取结果
    generator = crawl_baidu_news(keyword, max_count=20)
    news_list = []
    for event in generator:
        print(event)
        if event['type'] == 'data':
            news_list.append(event['data'])
            
    for news in news_list:
        print(news)
