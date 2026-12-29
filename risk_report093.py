"""Offline Farsi audit. No training dependencies or trading access."""
from review090 import load_report
import sys
def explain(r):
    a=r['comparison']['v090']
    base=a['base']
    realized=base['realized_including_partial_irr']
    open_gain=base['unrealized_irr']
    total=realized+open_gain
    book=a['strict_book']
    lines=['# گزارش ریسک و کیفیت سود',r['snapshot']['as_of'],
        'بازده تجمعی پایه {:.2%} و بازده فشار ترکیبی {:.2%} است.'.format(base['return'],a['combined']['return']),
        'سود و زیان محقق‌شده با احتساب فروش جزئی {:,.0f} ریال است.'.format(realized),
        'سود و زیان محقق‌نشده در {} موقعیت باز {:,.0f} ریال است.'.format(base['open_positions'],open_gain)]
    if total>0 and 0<=open_gain<=total:
        lines.append('سهم سود باز از سود کل {:.2%} است.'.format(open_gain/total))
    lines.append('در شبیه‌سازی دفتر سفارش {} موقعیت بسته شد. نتیجهٔ محقق‌شده {:,.0f} ریال بود.'.format(book['completed'],book['realized_including_partial_irr']))
    if book['realized_including_partial_irr']<0:
        lines.append('هشدار: نتیجهٔ محقق‌شده در شبیه‌سازی دفتر سفارش منفی است.')
    lines.append('تعداد اجرای واقعی تأییدشده صفر است. این ارزیابی تاریخی است و برای سفارش واقعی تأیید نشده است.')
    return '\n\n'.join(lines)
if __name__=='__main__':print(explain(load_report(sys.argv[1])))
