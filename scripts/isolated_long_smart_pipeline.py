"""تشغيل يومي لطوابير Long-Smart المعزولة.

يعالج حتى أربعة مقاطع من ملف واحد في اليوم. إذا فشل مقطع، يحذف ملف
الطابور المعزول كاملًا، ولا يعيد المحاولة في اليوم التالي.
"""
import long_smart_pipeline as pipeline
import publish_quota
import queue_utils

queue_utils.QUEUE_DIR_NAME = "long_smart_isolated_queue"
publish_quota.QUOTA_FILE_NAME = "long_smart_isolated_quota.json"
pipeline.DAILY_LIMIT = 4
pipeline.ISOLATED_MODE = True

if __name__ == "__main__":
    raise SystemExit(pipeline.run_daily_batch())
