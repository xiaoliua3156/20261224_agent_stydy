"""从标准输入的[{id, scores:[背景,概念,机制,证据]}]计算面试分数。"""
import json,sys
from decimal import Decimal,ROUND_HALF_UP

def calculate(rows):
    if not isinstance(rows,list): raise ValueError('需要已答题数组')
    ids=set();items=[];means=[]
    for row in rows:
        key=row['id'];scores=row['scores']
        if not isinstance(key,str)or key in ids:raise ValueError('题号必须是唯一字符串')
        if len(scores)!=4 or any(type(v)is not int or not 1<=v<=5 for v in scores):
            raise ValueError('每题四维，均为1至5的整数；未覆盖题不传入')
        ids.add(key);value=sum(Decimal(v)for v in scores)/4;means.append(value)
        items.append({'id':key,'scores':scores,'mean':float(value.quantize(Decimal('0.1'),rounding=ROUND_HALF_UP))})
    total=sum(means)/len(means)if means else None
    return {'items':items,'scored_count':len(items),'overall':float(total.quantize(Decimal('0.1'),rounding=ROUND_HALF_UP))if total is not None else None}

if __name__=='__main__':
    try:print(json.dumps(calculate(json.load(sys.stdin)),ensure_ascii=False))
    except (ValueError,KeyError,TypeError)as error:
        print(json.dumps({'error':str(error)},ensure_ascii=False));sys.exit(1)
