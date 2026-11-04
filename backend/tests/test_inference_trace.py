from app.services.inference_trace import STAGE,inference_stage,usage_summary


def test_nested_stage_is_restored():
    assert STAGE.get()=='generation'
    with inference_stage('planning'):
        with inference_stage('review'):assert STAGE.get()=='review'
        assert STAGE.get()=='planning'
    assert STAGE.get()=='generation'


def test_usage_trace_excludes_raw_provider_metadata():
    result=usage_summary({'prompt_tokens':10,'completion_tokens':20,'total_tokens':30,'api_key':'secret','source':'private',
        'completion_tokens_details':{'reasoning_tokens':12,'raw_reasoning':'private'},'prompt_tokens_details':{'cached_tokens':3},'input_tokens':'invalid'})
    assert result=={'prompt_tokens':10,'completion_tokens':20,'total_tokens':30,
        'completion_tokens_details':{'reasoning_tokens':12},'prompt_tokens_details':{'cached_tokens':3}}
