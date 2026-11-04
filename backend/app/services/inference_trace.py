"""Task-local stage names; no prompts or credentials in usage logs."""
import contextvars
from contextlib import contextmanager
STAGE=contextvars.ContextVar('inference_stage',default='generation')


@contextmanager
def inference_stage(name):
    token=STAGE.set(name)
    try:yield
    finally:STAGE.reset(token)


def usage_summary(usage):
    if not isinstance(usage,dict):return None
    keys=('prompt_tokens','completion_tokens','total_tokens','input_tokens','output_tokens')
    result={key:usage[key] for key in keys if type(usage.get(key)) in (int,float) and usage[key]>=0}
    for group,fields in (('completion_tokens_details',('reasoning_tokens',)),('prompt_tokens_details',('cached_tokens','cache_read_input_tokens','cache_creation_input_tokens'))):
        data=usage.get(group)
        if isinstance(data,dict):
            values={key:data[key] for key in fields if type(data.get(key)) in (int,float) and data[key]>=0}
            if values:result[group]=values
    return result
