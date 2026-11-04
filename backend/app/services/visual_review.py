"""Screenshot-based design review and route-scoped visual repair guidance."""
from __future__ import annotations

import json
import hashlib
import os

DEFAULT_MAX_REPAIR_PASSES = 2


def max_repair_passes() -> int:
    """Screenshot-review correction passes per run (VISUAL_REPAIR_MAX_PASSES, default 2)."""
    try:
        return max(0, int(os.environ.get('VISUAL_REPAIR_MAX_PASSES', DEFAULT_MAX_REPAIR_PASSES)))
    except ValueError:
        return DEFAULT_MAX_REPAIR_PASSES

def without_screenshot_payloads(rendered: dict) -> dict:
    """Keep compact browser evidence in run state; screenshots are transient model inputs."""
    return {**rendered, 'results': [
        {key: value for key, value in row.items() if key != 'visual_screenshot'}
        for row in rendered.get('results', [])
    ]}


def persist_review(state: dict, report: dict, attempt: int, improved_routes: list[str]) -> dict:
    """Save review findings before correction so failed edits retain evidence."""
    result={**report,'repair_attempts':attempt,'improved_routes':list(improved_routes)}
    result['remaining_actionable_findings']=sum(
        1 for route in result.get('routes',[]) for item in route.get('findings',[])
        if item.get('priority') in ('HIGH','MEDIUM','LOW'))
    result['quality_status']=quality_status(result)
    state['visual_review']=result
    state.setdefault('generated_files',{})['visual-review.json']=json.dumps(result,indent=2,ensure_ascii=False)
    return result


def review_visual_output(rendered: dict, plan: dict, configuration, usage: dict, progress=None, previous: dict | None = None) -> dict:
    """Review desktop/mobile renders with a vision-capable OpenAI-compatible model.

    A route whose screenshots are byte-identical to a route already reviewed in
    ``previous`` keeps that review instead of being sent to the model again.

    Unsupported providers or models produce an explicit skipped report; they do not
    turn otherwise valid website generation into a failure.
    """
    from app.services.providers import PROVIDER_BY_ID
    provider = 'custom' if getattr(configuration, 'provider', '') == 'openai-compatible' else getattr(configuration, 'provider', '')
    protocol = PROVIDER_BY_ID.get(provider, {}).get('protocol')
    if protocol not in ('openai', 'azure', 'eyq'):
        return {'status': 'SKIPPED', 'reason': 'The configured provider adapter does not support screenshot input.', 'routes': []}

    by_route = {}
    route_artifacts = {}
    for result in rendered.get('results', []):
        screenshot = result.get('visual_screenshot')
        if screenshot and result.get('viewport') in ('desktop', 'mobile'):
            by_route.setdefault(result.get('page'), {})[result['viewport']] = screenshot
            route_artifacts.setdefault(result.get('page'), {})[result['viewport']] = hashlib.sha256(screenshot.encode()).hexdigest()
    if not by_route:
        return {'status': 'SKIPPED', 'reason': 'No desktop/mobile screenshots were returned by browser validation.', 'routes': []}

    from app.services.llm import _provider_request
    from app.services.prompt_builder import build_agent_prompts
    contract = plan.get('screen_contract', {})
    prompts = plan.get('agent_prompts') or build_agent_prompts(contract, plan.get('mode', 'STANDARD'), plan.get('ui_technology', 'HTML'))
    route_prompts = prompts.get('route_prompts', {})
    screens = {item.get('route'): item for item in contract.get('screens', [])}
    reviewed = []
    earlier = {row.get('route'): row for row in (previous or {}).get('routes', [])
               if row.get('status') == 'REVIEWED' and row.get('artifact_fingerprint')}
    for route, viewports in by_route.items():
        screen = screens.get(route, {'route': route})
        artifact_fingerprint=hashlib.sha256(json.dumps(route_artifacts.get(route,{}),sort_keys=True).encode()).hexdigest()
        if earlier.get(route, {}).get('artifact_fingerprint') == artifact_fingerprint:
            reviewed.append({**earlier[route], 'reused': True})
            continue
        if progress:
            progress('Reviewing rendered visual quality: ' + str(screen.get('title') or route))
        route_brief=route_prompts.get(route,{})
        route_assets=[a for a in plan.get('assets',[]) if not a.get('route') or a.get('route')==route]
        content = [{'type': 'text', 'text': json.dumps({
            'mode': plan.get('mode'),
            'screen': {key: screen.get(key) for key in ('route', 'title', 'audience', 'sections', 'fields', 'controls', 'interactions', 'states', 'requirement_ids')},
            'shared_layout_contract': [item for item in screen.get('element_ownership',[]) if item.get('owner')=='SHARED_LAYOUT'],
            'navigation_plan': contract.get('navigation_plan') or plan.get('navigation_plan',{}),
            'route_task_brief': route_brief.get('task_brief',{}),
            'page_specific_design_prompt': route_brief.get('design'),
            'design_blueprint': plan.get('_visual_blueprints', {}).get(route) or plan.get('_screen_blueprint'),
            'design_system': prompts.get('global_brief', {}).get('visual_system', {}),
            'asset_roles': [{'role': a.get('role'), 'category': a.get('category'), 'name': a.get('name'), 'path':a.get('path')} for a in route_assets],
            'review_scope': 'Visual quality only: judge the actual rendered page against this route task and its screenshot. Check whether visible content matches the stated task, hierarchy, relevant media, action clarity, working-state cues and responsive adaptation. Do not infer correctness from hidden code.',
        }, ensure_ascii=False)}]
        for viewport in ('desktop', 'mobile'):
            image = viewports.get(viewport)
            if image:
                content.append({'type': 'text', 'text': viewport.upper() + ' viewport screenshot'})
                content.append({'type': 'image_url', 'image_url': {'url': image, 'detail': 'high'}})
        system = (
            'You are a senior visual product designer reviewing rendered UI screenshots. Give specific, actionable critique that materially improves perceived quality. '
            'Assess the complete rendered website, including the shared header, navigation, footer, hierarchy, composition, whitespace, typography, color use, component craft, relevant imagery/icons, and desktop/mobile adaptation. Compare the visible page to the supplied route task: flag content that belongs to a different screen, an empty or implausibly sparse task area, generic repeated cards where a different task pattern is needed, missing visual treatment for the primary action, or shared-shell elements that are visibly missing, misleading, or unusable. Flag customer-facing copy that narrates implementation (for example, describing a drawer, mock state, or internal preview controls) unless that explanation is explicitly useful to the user task. A concise prototype disclosure in an appropriate shared notice is allowed. '
            'Respect the supplied mode: DBIM must retain its existing shared identity, palette, font and shell; Standard may use modern expressive styling. '
            'Do not invent requirements: use visible mismatch with the supplied route task or clear visual defects only. Set scope=SHARED_SHELL for a defect confined to shared header/navigation/footer markup; use PAGE_BODY for screen content. '
            'Do not request unsupported SRS features, invented official identity, fake records, unrelated stock imagery, or backend behavior. '
            'Score 1-5, where 5 is polished and coherent. Return JSON {"score":1,"findings":[{"priority":"HIGH|MEDIUM|LOW","scope":"PAGE_BODY|SHARED_SHELL","area":"...","problem":"visible defect","fix":"specific change to make"}],"strengths":["..."]}. '
            'Every concrete finding is eligible for automatic correction. Use HIGH for a broken or materially misleading interface, MEDIUM for a major usability or visual-quality defect, and LOW for a specific polish issue. Do not downgrade visible defects merely to avoid correction. Do not invent defects; if the screenshot is already strong, return no findings.'
        )
        try:
            from app.services.inference_trace import inference_stage
            with inference_stage('visual-review'):
                response, counts = _provider_request(configuration, [
                    {'role': 'system', 'content': system}, {'role': 'user', 'content': content}
                ], 2200, json_output=True, read_timeout=180)
            for name, value in counts.items():
                if isinstance(value, (int, float)):
                    usage[name] = usage.get(name, 0) + value
            result = json.loads(response)
            score = result.get('score')
            findings = result.get('findings')
            if not isinstance(score, (int, float)) or not 1 <= score <= 5 or not isinstance(findings, list):
                raise ValueError('Visual reviewer response did not match the score/findings schema')
            valid = []
            for item in findings:
                if not isinstance(item, dict) or item.get('priority') not in ('HIGH', 'MEDIUM', 'LOW'):
                    continue
                if not all(isinstance(item.get(key), str) and item[key].strip() for key in ('area', 'problem', 'fix')):
                    continue
                finding={key: item[key][:700] for key in ('priority', 'area', 'problem', 'fix')}
                if item.get('scope') == 'SHARED_SHELL':
                    finding['scope']='SHARED_SHELL'
                valid.append(finding)
            reviewed.append({'route': route, 'artifact_fingerprint':artifact_fingerprint,'score': round(float(score), 1), 'findings': valid,
                             'strengths': [str(item)[:300] for item in result.get('strengths', [])[:5]], 'status': 'REVIEWED'})
        except Exception as error:
            reviewed.append({'route': route, 'status': 'UNAVAILABLE', 'reason': str(error)[:500], 'findings': []})
    actionable = sum(1 for page in reviewed for finding in page['findings'])
    unavailable = any(page['status'] != 'REVIEWED' for page in reviewed)
    return {'status': 'PARTIAL' if unavailable else 'COMPLETED', 'routes': reviewed,
            'actionable_findings': actionable, 'reviewer': getattr(configuration, 'model', None),
            'review_method': 'Rendered desktop/mobile screenshots; visual review is advisory and does not certify accessibility or standards compliance.'}


def repair_tasks(report: dict) -> list[dict]:
    """Convert actionable visual feedback into route-scoped implementation instructions."""
    repairs = []
    shell_findings=[]
    for page in report.get('routes', []):
        findings = [item for item in page.get('findings', []) if item.get('priority') in ('HIGH', 'MEDIUM', 'LOW')]
        body=[item for item in findings if item.get('scope')!='SHARED_SHELL']
        shell=[item for item in findings if item.get('scope')=='SHARED_SHELL']
        if body:
            repairs.append({'route': page['route'], 'findings': body})
        if shell:
            shell_findings.extend(shell)
    unique_shell=[];seen=set()
    for finding in shell_findings:
        key=(finding.get('area'),finding.get('problem'))
        if key not in seen:
            seen.add(key);unique_shell.append(finding)
    if unique_shell:
        repairs.append({'route':'/','scope':'SHARED_SHELL','findings':unique_shell})
    return repairs


def _finding_keys(report: dict) -> set[tuple[str, str, str]]:
    return {
        (str(route.get('route', '')), str(item.get('area', '')).strip().casefold(),
         ' '.join(str(item.get('problem', '')).casefold().split()))
        for route in report.get('routes', [])
        for item in route.get('findings', [])
        if item.get('priority') in ('HIGH', 'MEDIUM', 'LOW')
    }


def review_progressed(previous: dict | None, current: dict) -> bool:
    """Continue only when all routes were reviewed and quality measurably improved."""
    if current.get('status') != 'COMPLETED':
        return False
    if not isinstance(previous, dict):
        return True
    if previous.get('status') != 'COMPLETED':
        return False
    old_count=len(_finding_keys(previous))
    new_count=len(_finding_keys(current))
    if new_count < old_count:
        return True
    if new_count > old_count:
        return False
    old_scores=[item.get('score',0) for item in previous.get('routes',[]) if item.get('status')=='REVIEWED']
    new_scores=[item.get('score',0) for item in current.get('routes',[]) if item.get('status')=='REVIEWED']
    return bool(old_scores and new_scores and sum(new_scores)/len(new_scores)>sum(old_scores)/len(old_scores))


def improved_routes(previous: dict | None, current: dict) -> list[str]:
    """Return only routes whose actionable findings or score improved."""
    if not isinstance(previous, dict):
        return []
    old={item.get('route'):item for item in previous.get('routes',[]) if item.get('status')=='REVIEWED'}
    improved=[]
    for item in current.get('routes',[]):
        before=old.get(item.get('route'))
        if not before or item.get('status')!='REVIEWED':
            continue
        route=item.get('route')
        if (_finding_keys({'routes':[before]})- _finding_keys({'routes':[item]})) or item.get('score',0)>before.get('score',0):
            improved.append(route)
    return sorted(set(improved))


def review_regressed(previous: dict | None, current: dict) -> bool:
    """True when a correction made the completed review measurably worse."""
    if not isinstance(previous, dict) or previous.get('status') != 'COMPLETED' or current.get('status') != 'COMPLETED':
        return False
    if len(_finding_keys(current)) > len(_finding_keys(previous)):
        return True
    old_scores=[item.get('score',0) for item in previous.get('routes',[]) if item.get('status')=='REVIEWED']
    new_scores=[item.get('score',0) for item in current.get('routes',[]) if item.get('status')=='REVIEWED']
    return bool(old_scores and new_scores and sum(new_scores)/len(new_scores) < sum(old_scores)/len(old_scores))


def should_repair(report: dict, attempts: int, previous: dict | None = None, max_passes: int | None = None) -> bool:
    """Continue while actionable findings remain, each pass improves review evidence,
    and fewer than ``max_passes`` correction passes have run."""
    tasks=repair_tasks(report)
    if not tasks:return False
    if attempts >= (max_repair_passes() if max_passes is None else max_passes):return False
    if isinstance(previous,dict):
        old={row.get('route'):row.get('artifact_fingerprint') for row in previous.get('routes',[]) if row.get('status')=='REVIEWED'}
        current={row.get('route'):row.get('artifact_fingerprint') for row in report.get('routes',[]) if row.get('status')=='REVIEWED'}
        targeted=[task.get('route') for task in tasks]
        if targeted and all(route in old and route in current and old[route] and old[route]==current[route] for route in targeted):return False
    return review_progressed(previous, report)


def quality_status(report: dict) -> str:
    """Separate successful execution of visual review from the quality outcome."""
    if report.get('status') != 'COMPLETED':
        return 'REVIEW_INCOMPLETE'
    if report.get('actionable_findings', 0) or any(page.get('findings') for page in report.get('routes', [])):
        return 'NEEDS_IMPROVEMENT'
    return 'VISUAL_CHECKS_CLEAR'


def refresh_visual_report(rendered: dict, plan: dict, configuration, usage: dict, previous: dict | None = None) -> dict:
    """Re-review the latest rendered output after a user feedback update."""
    report = review_visual_output(rendered, plan, configuration, usage)
    previous = previous if isinstance(previous, dict) else {}
    report['repair_attempts'] = previous.get('repair_attempts', 0)
    report['improved_routes'] = previous.get('improved_routes', [])
    report['remaining_actionable_findings'] = sum(
        1 for route in report.get('routes', []) for item in route.get('findings', [])
        if item.get('priority') in ('HIGH', 'MEDIUM', 'LOW'))
    report['actionable_findings'] = report['remaining_actionable_findings']
    report['quality_status'] = quality_status(report)
    return report
