# -*- coding: utf-8 -*-
import os
import json
from openai import OpenAI

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
os.environ.setdefault('PYTHONUTF8', '1')

# 用刚才转录出来的真实文本测试
test_texts = [
    "一定一定要根据就业数据选大学 因为学科评估排名高 保研率高 升学率高 就业不一定好的 比如北方工业大学 北京科技 名气特别大 保研率升学率特别",
    "河北的什么河北大学河北科技 名气大 保研率高 升学率高 学科评估排名高 但是就业数据特别差 再比如你湖北的什么武汉科技 保研率升学率超级高",
    "工资高就选 缺得好企业不多 就在他分再高 名再大 升学率再高也别选 假如他就业数据同样好的前提 我再去对比谁的保研率高 升学率高",
]

client = OpenAI(
    api_key=os.environ.get('OPENAI_API_KEY', 'sk-xxx'),
    base_url=os.environ.get('OPENAI_BASE_URL', 'http://127.0.0.1:57321/v1')
)

for i, text in enumerate(test_texts):
    response = client.chat.completions.create(
        model='agnes-2.0-flash',
        messages=[{
            'role': 'user',
            'content': (
                '评估以下直播转录文本的知识密度，只返回0-1之间的数字：\n'
                '0.0-0.3: 闲聊、寒暄、水时长\n'
                '0.3-0.6: 有一些信息但不深入\n'
                '0.6-0.8: 讲解了具体概念或操作\n'
                '0.8-1.0: 深入讲解核心知识\n\n'
                f'文本：{text[:2000]}'
            )
        }],
        temperature=0.0
    )
    score = response.choices[0].message.content.strip()
    print(f'  片段{i}: 评分={score} | 文本={text[:60]}...')