<div align="center">

# OpenNodeShift

**بديل مجاني ومفتوح المصدر ومستضاف ذاتياً لـ NodeShift — منصة ذكاء اصطناعي خاصة للفرق الخاضعة للتنظيم.**

احجب البيانات الشخصية قبل أن يراها أي نموذج ذكاء اصطناعي. طبّق سياسة مؤسستك على كل رسالة.
سجّل كل شيء في سجل التدقيق. شغّله في أي مكان. ادمجه عبر واجهة متوافقة مع OpenAI.

[English](README.md) · [الهدف](GOAL.md) · [الخطة](docs/PLAN.md)

</div>

> **الحالة: نسخة MVP مبكرة (أساسية).** خدمة الكشف عن البيانات الحساسة وبوابة الذكاء الاصطناعي
> موجودة في المستودع ومختبرة محلياً. كل ميزة أخرى مذكورة أدناه **مخططة** ولم تُبنَ بعد.
> لا نعرض أي عرض حي أو أمر لا يعمل اليوم.

## ما الذي يعمل اليوم؟

| الميزة | الحالة |
|---|---|
| كشف البيانات الشخصية: بريد إلكتروني، هاتف، هوية إماراتية، آيبان، بطاقة، رقم ضريبي، مفتاح API، عنوان IP، علامة سرية، أسماء وعناوين (قاعدة تجريبية) | **يعمل (MVP)** |
| استبدال القيم بعناصر نائبة مثل `<PERSON_1>` واستعادتها في الرد | **يعمل (MVP)** |
| خريطة العناصر النائبة لكل محادثة (أسماء مختصرة، أرقام عربية-هندية) | **يعمل (MVP، في الذاكرة)** |
| واجهة متوافقة مع OpenAI: `/v1/models` و`/v1/chat/completions` | **يعمل (MVP، بدون بث)** |
| مزوّد صدى محلي (للتجربة والاختبار) ومزوّد متوافق مع OpenAI | **يعمل (MVP)** |
| سجل تدقيق لكل طلب بدون نص خام أو بيانات شخصية | **يعمل (MVP)** |
| الفشل المغلق: إذا تعطل الكشف يتوقف الطلب ولا يُرسل النص الخام | **يعمل (MVP)** |
| واجهة ويب عربية (RTL) | مخطط |
| حراس السياسة، الإدارة والأدوار، قاعدة المعرفة، الموصلات، الوكلاء، الاجتماعات | مخطط |
| نشر Docker كامل، Helm، نسخة معزولة تماماً | مخطط |

## البداية السريعة

### الطريقة 1: Docker Compose

```bash
cd deploy/compose
cp .env.example .env        # ثم ضع مفتاحاً خاصاً بك في ONDS_API_KEYS
docker compose up -d --build
curl -s http://127.0.0.1:8080/healthz
```

### الطريقة 2: بدون Docker (Python 3.12 فقط، بدون مكتبات خارجية)

```bash
# نافذة أولى: خدمة الكشف
ONDS_DETECT_PORT=8010 python services/detect/app.py

# نافذة ثانية: البوابة
ONDS_API_KEYS=onds_sk_dev_change_me ONDS_DETECT_URL=http://127.0.0.1:8010 \
  ONDS_GATEWAY_PORT=8080 python services/gateway/app.py
```

جرّب الآن:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about Emirates ID 784-1988-1234567-1."}]}'
```

- النموذج يرى: `<PERSON_1>` و`<EMAIL_ADDRESS_1>` و`<ORGANIZATION_1>` و`<EMIRATES_ID_1>` فقط.
- أنت ترى: القيم الحقيقية بعد الاستعادة.
- سجل التدقيق (`audit.jsonl`) يحتوي على أعداد الأنواع فقط، بدون أي قيمة حقيقية.

## اختبارات

```bash
python -m unittest discover -s tests -v
```

## التوثيق

- [`GOAL.md`](GOAL.md) — الهدف وقواعد العمل النظيف
- [`docs/PLAN.md`](docs/PLAN.md) — الخطة والمراحل
- [`research/specs/`](research/specs/) — المواصفات التسع (بالإنجليزية)
- [`docs/NEXT_STEPS.md`](docs/NEXT_STEPS.md) — الخطوات التالية مرتبة

## الرخصة

[AGPL-3.0](LICENSE).

*OpenNodeShift مشروع مستقل ومفتوح المصدر. ليس تابعاً لـ NodeShift ولا معتمداً منها. NodeShift علامة تجارية لمالكها.*
