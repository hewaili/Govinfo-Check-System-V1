import requests
from bs4 import BeautifulSoup
from urllib.parse import quote
import time
import random
import math
import datetime

def crawl_sogou_news(keyword, max_count=50):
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
    
    # 搜狗新闻每页10条
    max_pages = math.ceil(max_count / 10)
    
    count = 0
    
    for page in range(max_pages):
        # 如果已经收集够了，提前退出
        if count >= max_count:
            break
            
        # 搜狗新闻分页参数 page 从 1 开始
        url = f"https://news.sogou.com/news?mode=1&manual=true&query={encoded_keyword}&page={page + 1}"
        
        try:
            yield {'type': 'progress', 'message': f'正在抓取第 {page + 1}/{max_pages} 页 (搜狗)...'}
            print(f"Crawling Sogou page {page + 1}/{max_pages} (Target: {max_count})...")
            
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            response.encoding = 'utf-8' # 搜狗通常是utf-8，但有时可能是gbk
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 搜狗新闻列表项通常在 div.vrwrap 或 div.rb 中
            news_items = soup.select('.vrwrap')
            if not news_items:
                news_items = soup.select('.rb')
            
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
                    "source": "搜狗新闻",
                    "crawl_time": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }
                
                # 标题和链接
                title_element = item.select_one('h3 a')
                if not title_element:
                     title_element = item.select_one('.news-title a')

                if title_element:
                    news_data['title'] = title_element.get_text(strip=True)
                    # 搜狗链接可能包含重定向，这里直接取 href
                    news_data['url'] = title_element.get('href')
                    if news_data['url'] and news_data['url'].startswith('/'):
                         news_data['url'] = "https://news.sogou.com" + news_data['url']
                
                # 摘要
                summary_element = item.select_one('.news-detail')
                if not summary_element:
                     summary_element = item.select_one('.txt-box')
                
                if summary_element:
                    # 移除摘要中的来源信息（通常在 span 中）
                    for span in summary_element.select('span'):
                        span.decompose()
                    news_data['summary'] = summary_element.get_text(strip=True)

                # 来源和时间
                # 搜狗来源通常在 .news-info 或 .news-detail 下的文本中
                # 这里简化处理，如果能找到 span class="c-color-gray" 之类的
                source_element = item.select_one('.news-source')
                if not source_element:
                     source_element = item.select_one('.time') # 有时候是时间
                
                if source_element:
                     # 尝试提取来源，比较复杂，暂时默认“搜狗新闻”或从标题/摘要推断
                     pass

                # 封面图片
                img_element = item.select_one('.news-pic img')
                if img_element:
                    img_src = img_element.get('src')
                    if img_src and img_src.startswith('//'):
                        img_src = 'https:' + img_src
                    news_data['cover'] = img_src
                
                if news_data['title'] and news_data['url']:
                    if news_data['url'] not in seen_urls:
                        seen_urls.add(news_data['url'])
                        count += 1
                        yield {'type': 'data', 'data': news_data}
            
            # 随机延迟
            time.sleep(random.uniform(1, 2))
            
        except Exception as e:
            yield {'type': 'error', 'message': f'抓取第 {page + 1} 页时出错: {str(e)}'}
            print(f"Error crawling sogou news on page {page + 1}: {e}")
            continue
            
    yield {'type': 'done', 'count': count}
