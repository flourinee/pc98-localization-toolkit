#!/usr/bin/env python3
"""Dependency-aware, hash-bound localization and asset project manifests (v2/v1 reader)."""
from __future__ import annotations
import argparse
import copy
from datetime import datetime,timezone
import json
import re
from pathlib import Path
from collections.abc import Sequence

import sys
from .options import configured_args, RUN_OPTION_KEYS, TRANSLATION_OPTION_KEYS, validate_run_options, validate_review_options
from .project_vcs import ensure as ensure_project_vcs
from . import audit_ops as op_static
from . import text_manifest

FORMAT='pc98-localization-project-v2'
LEGACY='pc98-localization-project-v1'
DEPENDENCIES={'baseline':[],'unpack':['baseline'],'engine_spec':['unpack'],'extract':['engine_spec'],'terminology':['extract'],'translate':['terminology'],'polish':['translate'],'font':['polish'],'pack':['font'],'parser_verify':['pack'],'playtest':['parser_verify'],'release':['playtest']}
WORKFLOWS={'localization':DEPENDENCIES,'music':{'baseline':[],'music_rebuild':['baseline'],'audio_verify':['music_rebuild'],'release':['audio_verify']},'images':{'baseline':[],'image_rebuild':['baseline'],'native_verify':['image_rebuild'],'playtest':['native_verify'],'release':['playtest']},'font':{'baseline':[],'font':['baseline'],'font_verify':['font'],'release':['font_verify']},'disk':{'baseline':[],'disk_extract':['baseline'],'disk_pack':['disk_extract'],'disk_verify':['disk_pack'],'release':['disk_verify']}}
STATUSES={'pending','in_progress','complete','blocked','stale'}

from .errors import ManifestError, ToolkitError
from .io import atomic_json, read_json, sha256_file
from .contracts import ProjectManifest, ProjectReport
def now():return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def sha256(path):return sha256_file(path).upper()

def load(path: str | Path) -> ProjectManifest:
    data=read_json(path)
    validate_shape(data)
    validate_graph(graph(data))
    validate_graph({k:v.get('sources',[]) for k,v in data['artifacts'].items()})
    return data

def validate_shape(data):
    """Establish the serialized v1/v2 shape at a loader or explicit audit boundary."""
    def require(condition, message):
        if not condition:
            raise ManifestError(message)

    def names(value, label):
        require(isinstance(value, list) and all(isinstance(v, str) and v for v in value),
                label + ' must be a list of nonempty strings')
        require(len(value) == len(set(value)), label + ' contains duplicates')

    def hashes(value, label):
        require(isinstance(value, dict), label + ' must be an object')
        for key, fingerprint in value.items():
            require(isinstance(key, str) and bool(key), label + ' has an invalid role')
            require(fingerprint is None or isinstance(fingerprint, str) and
                    re.fullmatch(r'[0-9a-fA-F]{64}', fingerprint) is not None,
                    label + ' has an invalid SHA-256')

    require(isinstance(data, dict) and data.get('format') in (FORMAT, LEGACY),
            'unsupported or incomplete project manifest')
    project = data.get('project')
    require(isinstance(project, dict), 'project must be an object')
    require(isinstance(project.get('name'), str) and bool(project['name']), 'project.name is required')
    require(isinstance(project.get('workflow', 'localization'), str) and
            project.get('workflow', 'localization') in WORKFLOWS, 'unknown project workflow')
    artifacts, stages = data.get('artifacts'), data.get('stages')
    require(isinstance(artifacts, dict), 'artifacts must be an object')
    require(isinstance(stages, dict) and bool(stages), 'empty or invalid stage graph')
    for role, artifact in artifacts.items():
        require(isinstance(role, str) and bool(role) and isinstance(artifact, dict), 'invalid artifact entry')
        require(isinstance(artifact.get('path'), str) and bool(artifact['path']), role + ': path is required')
        require(type(artifact.get('bytes')) is int and artifact['bytes'] >= 0, role + ': invalid byte size')
        require(isinstance(artifact.get('sha256'), str) and
                re.fullmatch(r'[0-9a-fA-F]{64}', artifact['sha256']) is not None, role + ': invalid SHA-256')
        names(artifact.get('sources'), role + '.sources')
        if data['format'] == FORMAT:
            hashes(artifact.get('source_hashes'), role + '.source_hashes')
    for name, stage in stages.items():
        require(isinstance(name, str) and bool(name) and isinstance(stage, dict), 'invalid stage entry')
        require(isinstance(stage.get('status'), str) and stage['status'] in STATUSES, name + ': invalid stage status')
        names(stage.get('evidence'), name + '.evidence')
        if data['format'] == FORMAT:
            names(stage.get('depends_on'), name + '.depends_on')
            hashes(stage.get('input_hashes'), name + '.input_hashes')
    if data['format'] == LEGACY:
        require(set(stages) == set(DEPENDENCIES), 'legacy stage set differs')
    if 'artifact_history' in data:
        require(isinstance(data['artifact_history'], list), 'artifact_history must be a list')
def resolve_artifact(manifest,stored):return Path(stored) if Path(stored).is_absolute() else Path(manifest).parent/stored
def graph(data: ProjectManifest) -> dict[str, list[str]]:
    return DEPENDENCIES if data['format']==LEGACY else {k:v['depends_on'] for k,v in data['stages'].items()}
def validate_graph(nodes):
    visiting,done=set(),set()
    def visit(key):
        if key in visiting:raise ManifestError(f'dependency cycle at {key}')
        if key in done:return
        if key not in nodes:raise ManifestError(f'unknown dependency {key}')
        dependencies=nodes[key]
        if not isinstance(dependencies,list) or any(not isinstance(x,str) for x in dependencies) or len(set(dependencies))!=len(dependencies):
            raise ManifestError(f'invalid dependencies for {key}')
        visiting.add(key)
        for dep in dependencies:visit(dep)
        visiting.remove(key);done.add(key)
    for key in nodes:visit(key)
def selected_dependencies(dependencies, workflow, options, custom=False):
    """Select stages without claiming that omitted checks were performed."""
    selected = {key: options[key] for key in RUN_OPTION_KEYS if key in options}
    try:
        validate_run_options(selected)
        validate_review_options(options)
    except ValueError as error:
        raise ManifestError(str(error)) from error
    omitted = []
    def remove(name, record=True):
        if name not in dependencies:
            return
        upstream = dependencies.pop(name)
        for key, parents in dependencies.items():
            dependencies[key] = list(dict.fromkeys(dep for parent in parents for dep in (upstream if parent == name else [parent])))
        if record:
            omitted.append(name)
    if selected.get('skip_second_pass_and_review', False):
        remove('polish'); remove('review')
        omitted.extend(name for name in ('polish','review') if workflow == 'localization' and name not in omitted)
    elif workflow == 'localization' and not custom:
        if not options.get('require_two_pass', False):
            remove('polish')
        dependencies['review'] = ['polish'] if 'polish' in dependencies else ['translate']
        dependencies['font'] = ['review']
    if workflow == 'localization' and not custom:
        dependencies['translation_gaps'] = list(dependencies['font'])
        dependencies['font'] = ['translation_gaps']
    if workflow == 'images' and not custom:
        dependencies['image_verify'] = ['image_rebuild']
        dependencies['native_verify'] = ['image_verify']
    if not selected.get('allow_runtime_checks', True):
        remove('playtest'); remove('native_verify')
    deployment = selected.get('font_deployment', 'emulator')
    if deployment == 'embedded':
        if {'font_np2','font_dosbox_x'} & dependencies.keys():
            raise ManifestError('emulator font stages conflict with font_deployment=embedded')
        if 'font_embedded' in dependencies and 'font' not in dependencies['font_embedded']:
            raise ManifestError('font_embedded requires the font stage as an input')
        if 'font' in dependencies:
            dependencies.setdefault('font_embedded', ['font'])
            # Preparation stages may consume neutral glyphs and feed the adapter.
            # Redirecting those inputs would create a cycle through font_embedded.
            prerequisites = set()
            def collect_prerequisites(stage):
                for parent in dependencies[stage]:
                    if parent not in prerequisites:
                        prerequisites.add(parent)
                        collect_prerequisites(parent)
            collect_prerequisites('font_embedded')
            for name in list(dependencies):
                if name != 'font_embedded' and name not in prerequisites and 'font' in dependencies[name]:
                    dependencies[name] = ['font_embedded' if v == 'font' else v for v in dependencies[name]]
    elif custom and 'font_embedded' in dependencies:
        raise ManifestError('font_embedded requires font_deployment=embedded')
    elif selected.get('build_both_emulator_fonts', False):
        if 'font' not in dependencies:
            raise ManifestError('dual emulator fonts require a declared font stage')
        for stage in ('font_np2','font_dosbox_x'):
            dependencies.setdefault(stage, ['font'])
        for name in list(dependencies):
            if name not in ('font_np2','font_dosbox_x') and 'font' in dependencies[name]:
                dependencies[name] = ['font_np2','font_dosbox_x'] + [v for v in dependencies[name] if v != 'font']
    elif custom and {'font_np2','font_dosbox_x'} <= dependencies.keys():
        raise ManifestError('dual emulator stages conflict with build_both_emulator_fonts=false; select the single target explicitly')
    music = selected.get('build_music', False)
    if workflow == 'music' and not music:
        raise ManifestError('music workflow requires build_music=true')
    if not music:
        remove('music_rebuild', record=False)
    if music:
        if 'baseline' not in dependencies or 'release' not in dependencies:
            raise ManifestError('music construction requires baseline/release stages in a custom graph')
        dependencies.setdefault('music_rebuild', ['baseline'])
        dependencies.setdefault('audio_verify', ['music_rebuild'])
        dependencies['release'].append('audio_verify')
    if selected.get('extract_cg', False):
        if 'baseline' not in dependencies or 'release' not in dependencies:
            raise ManifestError('CG extraction requires baseline/release stages in a custom graph')
        dependencies.setdefault('cg_extract', ['baseline'])
        dependencies.setdefault('cg_verify', ['cg_extract'])
        dependencies['release'].append('cg_verify')
        if 'image_rebuild' in dependencies and not custom:
            dependencies['image_rebuild'].append('cg_verify')
    else:
        remove('cg_extract', record=False)
    if selected.get('build_hdi_image', False):
        if 'baseline' not in dependencies or 'release' not in dependencies:
            raise ManifestError('HDI construction requires baseline/release stages')
        inputs = [name for name in ('parser_verify','pack','audio_verify','cg_verify','font_verify','image_verify','disk_verify') if name in dependencies]
        dependencies.setdefault('hdi_template', ['baseline'])
        dependencies.setdefault('hdi_build', ['hdi_template', *inputs])
        dependencies.setdefault('hdi_verify', ['hdi_build'])
        dependencies['release'].append('hdi_verify')
        if 'playtest' in dependencies:
            dependencies['playtest'].append('hdi_verify')
    else:
        remove('hdi_build', record=False)
        remove('hdi_template', record=False)
    for name in dependencies:
        dependencies[name] = list(dict.fromkeys(dependencies[name]))
    return selected, omitted

def create(name,workflow='localization',dependencies=None,run_options=None,project_root=None,svn_repository=None):
    if not isinstance(name,str) or not name:raise ManifestError('project.name is required')
    if not isinstance(workflow,str) or workflow not in WORKFLOWS:raise ManifestError('unknown project workflow')
    custom = dependencies is not None
    dependencies=copy.deepcopy(dependencies if dependencies is not None else WORKFLOWS[workflow])
    if not dependencies:raise ManifestError('empty stage graph')
    validate_graph(dependencies)
    if run_options is None and 'font_embedded' in dependencies:
        raise ManifestError('font_embedded requires explicit font_deployment=embedded in run_options')
    selected, omitted = selected_dependencies(dependencies,workflow,run_options,custom) if run_options is not None else ({}, [])
    if not dependencies:raise ManifestError('empty stage graph after applying options')
    validate_graph(dependencies)
    project = {'name':name,'created_utc':now(),'workflow':workflow}
    if run_options is not None:
        project.update(run_options=selected,omitted_checks=omitted,completion_scope='selected-stages-only')
        project['translation_options'] = {k: run_options[k] for k in TRANSLATION_OPTION_KEYS if k in run_options}
    if run_options is not None and 'enable_project_vcs' in run_options:
        if run_options['enable_project_vcs'] and project_root is None:raise ManifestError('enabled project VCS requires project_root')
        if project_root is not None:
            project['version_control']=ensure_project_vcs(project_root,run_options['enable_project_vcs'],run_options.get('project_vcs_backend','auto'),svn_repository)
    return {'format':FORMAT,'project':project,'artifacts':{},'artifact_history':[],'stages':{key:{'depends_on':deps,'status':'pending','evidence':[],'input_hashes':{},'updated_utc':None} for key,deps in dependencies.items()}}
def evidence_roles(data: ProjectManifest, stage: str, evidence: Sequence[str] | None = None) -> set[str]:
    """Collect lineage from an established acyclic project graph."""
    roles=set(evidence if evidence is not None else data['stages'][stage]['evidence'])
    def stage_inputs(name):
        for dep in graph(data)[name]:
            roles.update(data['stages'][dep]['evidence']);stage_inputs(dep)
    stage_inputs(stage)
    def artifact_inputs(role):
        if role not in data['artifacts']:raise ManifestError(f'unknown evidence/source role {role}')
        for dep in data['artifacts'][role]['sources']:
            if dep not in roles:roles.add(dep);artifact_inputs(dep)
    for role in list(roles):artifact_inputs(role)
    return roles
def current_hashes(data: ProjectManifest, manifest: str | Path) -> tuple[dict[str, str | None], list[str]]:
    """Check current filesystem state; in-memory artifact shape is a caller contract."""
    actual: dict[str, str | None] = {}
    problems: list[str] = []
    for role,entry in data['artifacts'].items():
        try:
            path=resolve_artifact(manifest,entry['path'])
            actual[role]=sha256(path)
            if actual[role] != str(entry['sha256']).upper() or path.stat().st_size != entry['bytes']:
                problems.append(f'{role}: file hash/size differs')
        except OSError as error:
            actual[role]=None;problems.append(f'{role}: {error}')
    for role,entry in data['artifacts'].items():
        if data['format']==FORMAT:
            snapshots=entry['source_hashes']
            if set(snapshots)!=set(entry['sources']):
                problems.append(f'{role}: source fingerprint set differs')
            for dep,expected in snapshots.items():
                if actual.get(dep)!=expected:
                    problems.append(f'{role}: source {dep} changed')
    return actual,problems

def op_gate(data,manifest):
    if data['project'].get('workflow','localization')!='localization':
        return {'required':False,'ok':True,'status':'not-a-text-localization-workflow'}
    roles=data['artifacts']
    if 'text_manifest' not in roles or 'op_static_report' not in roles:
        return {'required':True,'ok':False,'status':'unverified','problems':['register text_manifest and op_static_report before static completion']}
    try:
        master=text_manifest.load(resolve_artifact(manifest,roles['text_manifest']['path']))
        path=resolve_artifact(manifest,roles['op_static_report']['path'])
        report=op_static.load_report(path)
        inputs=report.get('inputs',[])
        overrides=[entry['path'] for entry in sorted((item for item in inputs if item['role']=='override'),key=lambda item:item['order'])]
        font_map=next((item['path'] for item in inputs if item['role']=='font_map'),None)
        state=op_static.validate_report(path,master,overrides,encoding=report.get('encoding'),font_map=font_map)
        if state['ok']:
            registered={(resolve_artifact(manifest,entry['path']).resolve(),str(entry['sha256']).lower()) for entry in roles.values()}
            if any((Path(entry['path']).resolve(),entry['sha256']) not in registered for entry in inputs if entry['role']=='rebuilt'):
                raise ManifestError('register every rebuilt consumer stream covered by the OP report')
        return {'required':True,**state}
    except (OSError,ToolkitError,UnicodeError,json.JSONDecodeError) as error:
        return {'required':True,'ok':False,'status':'unverified','problems':[str(error)]}
def verify(data: ProjectManifest, manifest: str | Path) -> ProjectReport:
    """Explicitly verify raw project shape, dependencies and current completion evidence."""
    validate_shape(data)
    validate_graph(graph(data));validate_graph({k:v.get('sources',[]) for k,v in data['artifacts'].items()})
    return _verify_current(data, manifest)


def _verify_current(data: ProjectManifest, manifest: str | Path) -> ProjectReport:
    """Assess current evidence for a structurally valid project, without shape guards."""
    actual,problems=current_hashes(data,manifest)
    stale={}
    for name in graph(data):
        stage=data['stages'][name]
        if stage['status']=='stale':stale[name]=stage.get('invalidated_reason','stale evidence')
        if stage['status']=='complete':
            if not stage.get('evidence'):stale[name]='complete without evidence'
            for dep in graph(data)[name]:
                if data['stages'][dep]['status']!='complete':stale[name]=f'dependency {dep} incomplete'
            try:
                roles=evidence_roles(data,name)
                if data['format']==FORMAT:
                    snapshot=stage['input_hashes']
                    if set(snapshot)!=roles or any(actual.get(role)!=snapshot.get(role) for role in roles):
                        stale[name]='input/evidence fingerprints changed or missing'
                    if any(any(msg.startswith(role+':') for msg in problems) for role in roles):
                        stale[name]='artifact or its lineage is invalid'
            except ManifestError as error:stale[name]=str(error)
    changed=True
    while changed:
        changed=False
        for name,deps in graph(data).items():
            if name not in stale and any(dep in stale for dep in deps) and data['stages'][name]['status'] in ('complete','in_progress'):
                stale[name]='upstream evidence invalid';changed=True
    ops=op_gate(data,manifest)
    complete=all(v['status']=='complete' for v in data['stages'].values())
    if ops['required'] and not ops['ok']:
        for name in ('pack','parser_verify','op_verify','release'):
            if name in data['stages'] and data['stages'][name]['status']=='complete':stale.setdefault(name,'OP static evidence missing, failed or stale')
    return {'format':data['format'],'artifacts':len(data['artifacts']),'stages':len(data['stages']),'problems':problems,'stale_stages':stale,
            'ok':not problems and not stale and (not complete or ops['ok']),'ready':not problems and not stale and complete and ops['ok'],
            'op_static':ops,'omitted_checks':data.get('project',{}).get('omitted_checks',[]),'scope_note':'Hash, dependency and mandatory OP evidence for selected stages; omitted review/runtime checks are not completed checks. Project adapters must bind decoded streams to final containers.'}
def invalidate(data,manifest):
    result=_verify_current(data,manifest)
    for name,reason in result['stale_stages'].items():
        stage=data['stages'][name]
        stage.update(status='stale',invalidated_reason=reason,updated_utc=now())
def add_artifact(data,manifest,role,path,sources=()):
    path=Path(path).resolve()
    if not path.is_file():raise ManifestError('artifact does not exist')
    if len(set(sources))!=len(sources) or any(x not in data['artifacts'] for x in sources):
        raise ManifestError('duplicate/unknown source role')
    actual,problems=current_hashes(data,manifest)
    for source in sources:
        if any(p.startswith(source+':') for p in problems):
            raise ManifestError(f'source {source} is stale')
    try:stored=path.relative_to(Path(manifest).parent.resolve()).as_posix()
    except ValueError:stored=str(path)
    entry={'path':stored,'bytes':path.stat().st_size,'sha256':sha256(path),'sources':list(sources),'source_hashes':{r:actual[r] for r in sources},'registered_utc':now()}
    previous=data['artifacts'].get(role)
    data['artifacts'][role]=entry
    validate_graph({k:v.get('sources',[]) for k,v in data['artifacts'].items()})
    if previous and previous!=entry:data.setdefault('artifact_history',[]).append({'role':role,'entry':previous})
    invalidate(data,manifest)
def set_stage(data,manifest,name,status,evidence):
    if name not in data['stages'] or status not in STATUSES:raise ManifestError('unknown stage/status')
    if len(evidence)!=len(set(evidence)) or any(r not in data['artifacts'] for r in evidence):raise ManifestError('duplicate/unknown evidence')
    report=_verify_current(data,manifest)
    if status=='complete':
        if not evidence:raise ManifestError('complete requires evidence')
        for dep in graph(data)[name]:
            if data['stages'][dep]['status']!='complete' or dep in report['stale_stages']:raise ManifestError(f'dependency {dep} is incomplete/stale')
        if name in ('pack','parser_verify','op_verify','release') and report['op_static']['required'] and not report['op_static']['ok']:
            raise ManifestError('OP static checks are unverified; cannot complete this stage')
    roles=evidence_roles(data,name,evidence)
    actual,problems=current_hashes(data,manifest)
    if status=='complete' and any(any(p.startswith(r+':') for p in problems) for r in roles):
        raise ManifestError('completion evidence or source lineage is invalid')
    stage=data['stages'][name]
    stage.update(status=status,evidence=list(evidence),input_hashes={r:actual[r] for r in roles},updated_utc=now())
    stage.pop('invalidated_reason',None)
    invalidate(data,manifest)
def migrate(data,manifest):
    if data['format']!=LEGACY:raise ManifestError('migration requires v1')
    report=verify(data,manifest)
    if report['problems'] or any(reason!='OP static evidence missing, failed or stale' for reason in report['stale_stages'].values()):
        raise ManifestError('legacy integrity failed: '+str(report))
    result=copy.deepcopy(data);result['format']=FORMAT;result['artifact_history']=[]
    for role,entry in result['artifacts'].items():
        entry['path']=str(resolve_artifact(manifest,entry['path']).resolve())
        entry['source_hashes']={r:result['artifacts'][r]['sha256'].upper() for r in entry.get('sources',[])}
    for name,stage in result['stages'].items():
        stage['depends_on']=DEPENDENCIES[name];stage['input_hashes']={}
        if stage['status']=='complete':
            stage.update(legacy_status='complete',status='stale',invalidated_reason='v1 has no historical input snapshots; reconcile hash-bound reports before reattaching completion')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('init');q.add_argument('--manifest',type=Path,required=True);q.add_argument('--name',required=True);q.add_argument('--workflow',choices=WORKFLOWS,default='localization');q.add_argument('--stages-file',type=Path);q.add_argument('--force',action='store_true')
    q.add_argument('--project-root',type=Path);q.add_argument('--svn-repository',type=Path)
    q=sub.add_parser('add-artifact');q.add_argument('--manifest',type=Path,required=True);q.add_argument('--role',required=True);q.add_argument('--path',type=Path,required=True);q.add_argument('--source',action='append',default=[])
    q=sub.add_parser('set-stage');q.add_argument('--manifest',type=Path,required=True);q.add_argument('--stage',required=True);q.add_argument('--status',choices=sorted(STATUSES),required=True);q.add_argument('--evidence',action='append',default=[])
    q=sub.add_parser('verify');q.add_argument('--manifest',type=Path,required=True);q.add_argument('--require-complete',action='store_true')
    q=sub.add_parser('migrate');q.add_argument('--manifest',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    a=configured_args(p, "build-pc98-release", "project_manifest.py")
    try:
        if a.command=='init':
            if a.manifest.exists() and not a.force:raise FileExistsError(a.manifest)
            dependencies=json.loads(a.stages_file.read_text(encoding='utf-8-sig')) if a.stages_file else None
            data=create(a.name,a.workflow,dependencies,a.pc98_options or None,a.project_root or a.manifest.parent,a.svn_repository);atomic_json(a.manifest,data)
        else:
            data=load(a.manifest)
            if a.command=='verify':
                result=verify(data,a.manifest);print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['ok'] and (not a.require_complete or result['ready']) else 1
            if a.command=='migrate':
                if a.out.exists():raise FileExistsError('use a new migration output')
                atomic_json(a.out,migrate(data,a.manifest));return 0
            if data['format']!=FORMAT:raise ManifestError('migrate v1 before modifying it')
            if a.command=='add-artifact':add_artifact(data,a.manifest,a.role,a.path,a.source)
            else:set_stage(data,a.manifest,a.stage,a.status,a.evidence)
            atomic_json(a.manifest,data)
        print('project manifest updated');return 0
    except Exception as e:p.error(str(e))
if __name__=='__main__':raise SystemExit(main())
