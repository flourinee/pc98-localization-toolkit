"""Cross-module behavioral regression tests with synthetic inputs and licensed font fixtures."""
import copy
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile

SKILLS=Path(__file__).resolve().parents[2]
def module(name,skill,file):
    path=SKILLS/skill/'scripts'/file
    sys.path.insert(0,str(path.parent))
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);sys.modules[name]=result;spec.loader.exec_module(result)
    return result
tm=module('text_manifest','build-pc98-text-toolchain','text_manifest.py')
engine=module('engine_adapter','build-pc98-text-toolchain','engine_adapter.py')
terms=module('terminology','translate-pc98-text','terminology.py')
context=module('prepare_context','translate-pc98-text','prepare_context.py')
unified=module('audit_translation','translate-pc98-text','audit_translation.py')
op_audit=module('audit_ops','build-pc98-text-toolchain','audit_ops.py')
images=module('indexed_compare','rebuild-pc98-images','indexed_compare.py')
audio=module('audit_audio','rebuild-pc98-music','audit_audio.py')
fonts=module('build_font_interchange','build-pc98-fonts','build_font_interchange.py')
sources=module('font_sources','build-pc98-fonts','font_sources.py')
collector=module('collect_effective_chars','build-pc98-fonts','collect_effective_chars.py')
projects=module('project_manifest','build-pc98-release','project_manifest.py')
import pc98_options as run_options
from common.pc98_font import FontLayout,build_font_map,load_font_map,FontToolError

def dump(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    return path
def fixture(root,texts=('Alpha',)):
    files=[]
    for index,text in enumerate(texts):
        name=f'F{index}.BIN';raw=b'\x01'+text.encode('utf-8')+b'\x00'
        (root/name).write_bytes(raw)
        files.append({'file':name,'records':[
            {'id':f'f{index}:start','kind':'control','offset':0,'length':1,'raw_hex':'01','name':'begin'},
            {'id':f'f{index}:text','kind':'text','offset':1,'length':len(raw)-2,'raw_hex':raw[1:-1].hex(),'original_text':text,'codec':'utf-8','scene':'scene','speaker':'guard','byte_limit':200},
            {'id':f'f{index}:end','kind':'control','offset':len(raw)-1,'length':1,'raw_hex':'00','name':'end'}]})
    return tm.create({'adapter_id':'test-utf8-v1','files':files},root)
def run(script,*args,ok=0):
    result=subprocess.run([sys.executable,'-X','utf8','-B',str(script),*map(str,args)],capture_output=True,text=True,encoding='utf-8')
    if result.returncode!=ok:raise AssertionError(result.stdout+'\n'+result.stderr)
    return result
def set_csv(path,edit):
    with path.open(encoding='utf-8-sig',newline='') as handle:
        reader=csv.DictReader(handle);fields=reader.fieldnames;rows=list(reader)
    edit(rows)
    with path.open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(rows)
def term_data():
    return {'format':'pc98-terminology-v1','version':'1','terms':[{'id':'captain','source':'Alpha','approved_translation':'Beta','status':'approved'}]}
def review(row):
    return {'id':row['id'],'source_sha256':tm.digest(row['original_text'].encode()),'translation_sha256':tm.digest(row['translation_final'].encode()),'coverage':'full','first_pass_reviewed':True,'second_pass_reviewed':True,'accuracy':'pass','terminology':'pass','voice':'pass','context_refs':['scene'],'pending_actions':[],'translation_agent':'translator-1','review_agent':'reviewer-2'}

def make_op_report(root,data,encoding='shift_jis',overrides=()):
    """Build and replay real synthetic consumer bytes, rather than fabricating passing flags."""
    adapter_path=Path(__file__).with_name('op_test_fixture.py')
    profile=dump(root/'op-profile.json',{'format':op_audit.PROFILE_FORMAT,'adapter_id':data['adapter_id'],'encoding':encoding,
        'adapter':{'path':str(adapter_path),'sha256':tm.digest(adapter_path.read_bytes())},
        'op_spec':{'path':str(adapter_path),'sha256':tm.digest(adapter_path.read_bytes())}})
    master=dump(root/'op-master.json',data)
    rebuilt=root/'op-rebuilt';rebuilt.mkdir(exist_ok=True)
    factory=op_audit.load_factory(adapter_path)
    effective={row['id']:row for row in op_audit.effective_projection(data,overrides)}
    for entry in data['files']:
        adapter=factory({'encoding':encoding},entry)
        output=rebuilt/entry['file'];output.parent.mkdir(parents=True,exist_ok=True)
        original=(root/entry['file']).read_bytes()
        output.write_bytes(adapter.rebuild(original,{row['offset']:effective[row['id']]['text'] for row in entry['records'] if row['kind']=='text'}))
    result=op_audit.audit(master,root,rebuilt,profile,overrides)
    if not result['ok']:raise AssertionError(result)
    return dump(root/'op-audit.json',result)

class TextTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.data=fixture(self.root)
        self.csv=self.root/'view.csv';self.ctl=self.root/'controls.json'
        tm.export_views(self.data,self.csv,self.ctl)
    def tearDown(self):self.temp.cleanup()
    def test_no_edit_import_and_raw_identity(self):
        self.assertEqual(tm.import_view(self.data,self.csv),self.data)
        self.assertEqual(bytes.fromhex(''.join(r['raw_hex'] for r in self.data['files'][0]['records'])),(self.root/'F0.BIN').read_bytes())
    def test_csv_edit_and_stale_rejection(self):
        set_csv(self.csv,lambda rows:rows[0].update(translation_final='Beta'))
        revised=tm.import_view(self.data,self.csv)
        self.assertEqual(revised['files'][0]['records'][1]['translation_final'],'Beta')
        with self.assertRaises(ValueError):tm.import_view(revised,self.csv)
    def test_duplicate_missing_and_identity_rejected(self):
        for edit in (lambda rows:rows.append(dict(rows[0])),lambda rows:rows.clear(),lambda rows:rows[0].update(raw_hex='00')):
            tm.export_views(self.data,self.csv,self.ctl);set_csv(self.csv,edit)
            with self.assertRaises(ValueError):tm.import_view(self.data,self.csv)
    def test_source_coverage_and_duplicate_ids(self):
        for edit in (lambda d:d['files'][0]['records'][1].update(offset=2),lambda d:d['files'][0]['records'][1].update(id='f0:start'),lambda d:d['files'][0].update(sha256='0'*64)):
            data=copy.deepcopy(self.data);edit(data)
            with self.assertRaises(ValueError):tm.validate(data)
    def test_duplicate_csv_columns_rejected(self):
        content=self.csv.read_text(encoding='utf-8-sig')
        lines=content.splitlines()
        lines[0]+=",translation_final"
        lines[1]+=",conflicting value"
        self.csv.write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
        with self.assertRaises(ValueError):tm.import_view(self.data,self.csv)
    def test_moved_capacity_tool_rejects_growth(self):
        original=self.root/'original';rebuilt=self.root/'rebuilt'
        original.mkdir();rebuilt.mkdir()
        (original/'resource').write_bytes(b'A'*100)
        (rebuilt/'resource').write_bytes(b'A'*101)
        run(SKILLS/'build-pc98-release'/'scripts'/'audit_capacity.py','--original-root',original,'--rebuilt-root',rebuilt,'--max-growth','0',ok=1)
    def test_migration_preserves_translations_and_checks_controls(self):
        set_csv(self.csv,lambda rows:rows[0].update(translation_draft='Beta',translation_final='Beta'))
        old=copy.deepcopy(self.data);old['format']='pc98-stream-manifest-v1'
        old['files'][0]['records'][1]={'id':'f0:text','kind':'text','offset':1,'length':5}
        ctl=tm.read_json(self.ctl)
        upgraded=tm.migrate(old,self.csv,ctl,self.root)
        self.assertEqual(upgraded['files'][0]['records'][1]['translation_final'],'Beta')
        source = self.root / old['files'][0]['file']
        original = source.read_bytes()
        run(SKILLS/'build-pc98-text-toolchain/scripts/text_manifest.py', 'migrate', '--manifest', dump(self.root/'old.json', old),
            '--csv', self.csv, '--controls', self.ctl, '--source-root', self.root, '--out', source, ok=2)
        self.assertEqual(source.read_bytes(), original)
        ctl['files'][0]['records'][0]['raw_hex']='ff'
        with self.assertRaises(ValueError):tm.migrate(old,self.csv,ctl,self.root)
    def test_override_precedence_hash_and_untranslated_protection(self):
        row=self.data['files'][0]['records'][1]
        override=dump(self.root/'override.json',[{'id':row['id'],'translation_final':'中文','source_sha256':tm.digest(b'Alpha'),'expected_translation_sha256':tm.digest(b'Alpha')}])
        resolved=tm.effective_records(self.data,[override]);self.assertEqual(resolved[0]['effective_text'],'中文')
        with self.assertRaises(ValueError):tm.effective_records(self.data,[override,override])
        master=dump(self.root/'master.json',self.data)
        result=collector.collect(master)
        self.assertEqual(result['characters'],[]);self.assertEqual(len(result['active_originals']),1)
        result=collector.collect(master,[override]);self.assertEqual(result['characters'],['中','文'])
    def test_context_uses_complete_scene_and_only_confirmed_edges(self):
        data=fixture(self.root,('Alpha','Second','Third'))
        data['files'][2]['records'][1]['scene']='other'
        data['context']={'edges':[{'from_id':'f0:text','to_id':'f2:text','confirmed':True},{'from_id':'f1:text','to_id':'missing','confirmed':False}]}
        result=context.prepare(data)
        self.assertEqual(len(result['batches'][0]['rows']),2)
        self.assertEqual(result['batches'][0]['rows'][0]['draft_sha256'],tm.digest(b''))
        self.assertEqual(result['batches'][0]['rows'][0]['effective_translation_sha256'],tm.digest(b'Alpha'))
        self.assertEqual(result['batches'][0]['branch_target_context'][0]['id'],'f2:text')
        data['context']['edges'][1]['confirmed']=True
        with self.assertRaises(ValueError):context.prepare(data)

class PointerAdapter(engine.EngineAdapter):
    def decode_next(self,data,offset,state):
        if offset==0:return engine.Token('control',0,2,data[:2],name='jump',metadata={'id':'jump'})
        if data[offset]==0:return engine.Token('control',offset,1,b'\0',name='end',metadata={'id':'end'})
        end=data.index(0,offset)
        return engine.Token('text',offset,end-offset,data[offset:end],text=data[offset:end].decode(),metadata={'id':'body'})
    def encode_text(self,text,token):return text.encode()
    def references(self,data):
        target=next((t.metadata['id'] for t in self.parse(data) if t.offset==data[1]),'invalid')
        return [engine.Reference('jump','target',target)]
    def validate_fixup(self,original,rebuilt,before,after,fixup):
        if before.raw[0]!=after.raw[0] or len(after.raw)!=2:raise engine.AdapterError('not an address-only change')

class AdapterTests(unittest.TestCase):
    def test_valid_declared_relocation_and_wrong_target(self):
        adapter=PointerAdapter();old=b'\xf0\x04AB\0';new=b'\xf0\x05ABC\0'
        adapter.verify_rebuild(old,new,fixups=(engine.StructuralFixup('jump',old[:2],new[:2],'end target relocated'),))
        bad=b'\xf0\x02ABC\0'
        with self.assertRaises(engine.AdapterError):adapter.verify_rebuild(old,bad,fixups=(engine.StructuralFixup('jump',old[:2],bad[:2],'declared'),))
    def test_undeclared_change_and_unused_fixup(self):
        adapter=PointerAdapter();old=b'\xf0\x04AB\0';new=b'\xf0\x05ABC\0'
        with self.assertRaises(engine.AdapterError):adapter.verify_rebuild(old,new)
        with self.assertRaises(engine.AdapterError):adapter.verify_rebuild(old,old,fixups=(engine.StructuralFixup('jump',old[:2],old[:2],'unused'),))
    def test_default_base_rejects_structural_allowance(self):
        adapter=PointerAdapter();adapter.validate_fixup=engine.EngineAdapter.validate_fixup.__get__(adapter)
        with self.assertRaises(engine.AdapterError):adapter.verify_rebuild(b'\xf0\x04AB\0',b'\xf0\x05ABC\0',fixups=(engine.StructuralFixup('jump',b'\xf0\x04',b'\xf0\x05','moved'),))
    def test_unknown_bytes_stay_raw(self):
        class Unknown(PointerAdapter):
            def decode_next(self,data,offset,state):return engine.Token('unknown',offset,1,data[offset:offset+1],metadata={'id':str(offset)})
        with self.assertRaises(engine.AdapterError):Unknown().verify_rebuild(b'A',b'B',fixups=(engine.StructuralFixup('0',b'A',b'B','not allowed'),))
    def test_legacy_self_tests(self):engine.self_test()

class TranslationTests(unittest.TestCase):
    def test_single_translation_with_current_proofreading_passes_without_second_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);data=fixture(root);row=data['files'][0]['records'][1]
            row.update(translation_draft='Beta',translation_final='Beta')
            row.pop('translation_second',None)
            record=review(row);record['second_pass_reviewed']=False
            master=dump(root/'master.json',data);glossary=dump(root/'terms.json',term_data())
            ledger=dump(root/'ledger.json',[record]);op_report=make_op_report(root,data)
            result=unified.audit(master,glossary,ledger,op_report=op_report)
            self.assertTrue(result['ok'],result)
            self.assertTrue(result['review_complete'])
            self.assertFalse(unified.audit(master,glossary,ledger,op_report=op_report,require_two_pass=True)['ok'])
            record['pending_actions']=['Resolve the source-style finding'];dump(ledger,[record])
            self.assertFalse(unified.audit(master,glossary,ledger,op_report=op_report)['ok'])

    def test_explicit_target_encoding(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);data=fixture(root);row=data['files'][0]['records'][1]
            row.update(translation_draft='队长',translation_final='队长')
            glossary=term_data();glossary['terms'][0]['approved_translation']='队长'
            result=unified.audit(dump(root/'master.json',data),dump(root/'terms.json',glossary),dump(root/'ledger.json',[review(row)]),encoding='utf-8',op_report=make_op_report(root,data,'utf-8'))
            self.assertTrue(result['ok'],result)
            self.assertEqual(result['settings']['target_encoding'],'utf-8')
            self.assertNotIn('path',result['review_evidence']['inputs']['csv'])
    def test_scope_exception_alias_conflict_and_pending(self):
        record={'id':'1','original_text':'Alpha','effective_text':'Wrong','scope':'editable','scene':'S','speaker':'A'}
        data=term_data();data['terms'][0]['scope']={'scenes':['other']}
        self.assertTrue(terms.audit_terms(data,[record])['ok'])
        data['terms'][0]['scope']={}
        self.assertFalse(terms.audit_terms(data,[record])['ok'])
        data['terms'][0]['exceptions']=[{'id':'1','reason':'quoted'}]
        self.assertTrue(terms.audit_terms(data,[record])['ok'])
        data['terms'].append({'id':'other','source':'Else','aliases':['Alpha'],'approved_translation':'Different','status':'approved'})
        self.assertFalse(terms.audit_terms(data,[record])['integrity_ok'])
        data=term_data();data['terms'][0]['status']='pending';record['effective_text']='Beta'
        self.assertFalse(terms.audit_terms(data,[record])['ok'])
    def test_independent_current_review_and_stale_ledger(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);data=fixture(root);row=data['files'][0]['records'][1];row.update(translation_draft='Beta',translation_final='Beta')
            master=dump(root/'master.json',data);glossary=dump(root/'terms.json',term_data());ledger=dump(root/'ledger.json',[review(row)])
            result=unified.audit(master,glossary,ledger,op_report=make_op_report(root,data));self.assertTrue(result['ok'],result)
            stale=review(row);stale['translation_sha256']='0'*64;dump(ledger,[stale])
            result=unified.audit(master,glossary,ledger);self.assertFalse(result['review_evidence']['integrity_ok'])
            current=review(row);current['review_agent']=current['translation_agent'];dump(ledger,[current])
            self.assertEqual(unified.audit(master,glossary,ledger)['independent_review_missing'],['f0:text'])

class TranslationWorkflowTests(unittest.TestCase):
    def resolve(self,root,values):
        path=dump(root/'translation.json',{'format':run_options.CONFIG_FORMAT,'skill':'translate-pc98-text','options':values,'context':{}})
        return run_options.resolve(path)['translate-pc98-text']

    def test_default_plan_has_one_translation_and_keeps_review(self):
        with tempfile.TemporaryDirectory() as temp:
            entry=self.resolve(Path(temp),{})
        plan=entry['execution_plan']
        self.assertEqual(plan['translation']['draft'], 'agent-selected')
        self.assertEqual(plan['translation']['second_pass'],'not-requested')
        self.assertTrue(plan['translation']['review_required'])
        data=projects.create('single','localization',run_options=entry['options'])
        self.assertNotIn('polish',data['stages'])
        self.assertEqual(data['stages']['review']['depends_on'],['translate'])
        self.assertEqual(data['stages']['translation_gaps']['depends_on'],['review'])

    def test_explicit_extra_translation_and_explicit_review_skip_remain_distinct(self):
        for values,polish,review_required in (({'require_two_pass':True},True,True),
                                             ({'skip_second_pass_and_review':True},False,False)):
            with self.subTest(values=values),tempfile.TemporaryDirectory() as temp:
                entry=self.resolve(Path(temp),values)
                plan=entry['execution_plan']
                self.assertEqual(plan['translation']['second_pass'], 'required' if polish else 'skipped')
                self.assertEqual(plan['translation']['review_required'],review_required)
                data=projects.create('explicit','localization',run_options=entry['options'])
                self.assertEqual('polish' in data['stages'],polish)
                self.assertEqual('review' in data['stages'],review_required)


class ImageTests(unittest.TestCase):
    def test_palette_transparency_and_unused_colors(self):
        a=images.Frame(2,1,b'\0\1',((0,0,0),(255,0,0),(0,255,0)))
        b=images.Frame(2,1,b'\0\1',((0,0,0),(0,0,255),(0,255,0)))
        report=images.compare_frames(a,b)
        self.assertEqual(report['pixel_indices']['count'],0);self.assertEqual(report['visible_rgba']['count'],1)
        unused=images.Frame(2,1,a.indices,((0,0,0),(255,0,0),(255,255,255)))
        report=images.compare_frames(a,unused);self.assertFalse(report['identical']);self.assertTrue(report['visible_rgba_identical'])
        trans=images.Frame(2,1,a.indices,a.palette,1)
        self.assertFalse(images.compare_frames(a,trans)['transparency_equal'])
    def test_invalid_geometry_and_indices(self):
        a=images.Frame(1,1,b'\0',((0,0,0),))
        with self.assertRaises(ValueError):images.compare_frames(a,images.Frame(2,1,b'\0\0',a.palette))
        with self.assertRaises(ValueError):images.Frame(1,1,b'\1',a.palette).validate()
    def test_existing_vram_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            run(SKILLS/'debug-pc98-dosbox-x'/'scripts'/'self_test.py','--out-dir',Path(temp)/'checks')

class AudioTests(unittest.TestCase):
    def make_audio(self,root,samples):
        path=root/'audio.wav'
        with wave.open(str(path),'wb') as wav:wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(8000);wav.writeframes(struct.pack('<'+'h'*len(samples),*samples))
        evidence=dump(root/'ending.json',{'ending':'natural','fixture':True})
        track={'path':path.name,'sha256':audio.sha(path),'ending':'natural','expected_duration_seconds':len(samples)/8000,'ending_evidence':{'path':evidence.name,'sha256':audio.sha(evidence)}}
        return path,track
    def test_full_read_silence_clip_and_truncation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path,track=self.make_audio(root,[100,-100]*100);self.assertEqual(audio.audit_track(track,root)['status'],'verified')
            path,track=self.make_audio(root,[0]*100);self.assertIn('silent output',audio.audit_track(track,root)['problems'])
            path,track=self.make_audio(root,[32767,-32768]*100);self.assertIn('full-scale samples require clipping review',audio.audit_track(track,root)['problems'])
            path.write_bytes(path.read_bytes()[:-3]);track['sha256']=audio.sha(path)
            self.assertEqual(audio.audit_track(track,root)['status'],'failed')
    def test_loop_channels_budget_and_duration(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);path,track=self.make_audio(root,[100]*100)
            track.update(ending='loop',active_channels=['a','b'],loops_per_channel={'a':2})
            self.assertEqual(audio.audit_track(track,root)['status'],'failed')
            track['loops_per_channel']['b']=2;self.assertEqual(audio.audit_track(track,root)['status'],'verified')
            track['budget_exhausted']=True;self.assertEqual(audio.audit_track(track,root)['status'],'failed')
    def test_real_compressed_decode(self):
        import imageio_ffmpeg
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);path,track=self.make_audio(root,[100,-100]*400)
            ffmpeg=imageio_ffmpeg.get_ffmpeg_exe();flac=root/'audio.flac'
            subprocess.run([ffmpeg,'-v','error','-i',str(path),str(flac)],check=True)
            track.update(path=flac.name,sha256=audio.sha(flac))
            self.assertEqual(audio.audit_track(track,root,ffmpeg)['status'],'verified')
            flac.write_bytes(flac.read_bytes()[:30]);track['sha256']=audio.sha(flac)
            self.assertEqual(audio.audit_track(track,root,ffmpeg)['status'],'failed')

class ProjectTests(unittest.TestCase):
    def test_invalidation_and_unrelated_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);manifest=root/'project.json'
            data=projects.create('test',dependencies={'base':[],'a':['base'],'b':['base']})
            master=fixture(root);op_path=make_op_report(root,master)
            projects.add_artifact(data,manifest,'text_manifest',root/'op-master.json')
            projects.add_artifact(data,manifest,'rebuilt_stream',root/'op-rebuilt/F0.BIN',['text_manifest'])
            projects.add_artifact(data,manifest,'op_static_report',op_path,['text_manifest','rebuilt_stream'])
            for role in ('base','a','b'):
                path=root/(role+'.txt');path.write_text(role)
                projects.add_artifact(data,manifest,role,path,[] if role=='base' else ['base'])
                projects.set_stage(data,manifest,role,'complete',[role])
            self.assertTrue(projects.verify(data,manifest)['ready'])
            (root/'a.txt').write_text('changed')
            before=copy.deepcopy(data);result=projects.verify(data,manifest);self.assertEqual(data,before);self.assertIn('a',result['stale_stages']);self.assertNotIn('b',result['stale_stages'])
            projects.add_artifact(data,manifest,'a',root/'a.txt',['base'])
            self.assertEqual(data['stages']['a']['status'],'stale');self.assertEqual(data['stages']['b']['status'],'complete')
    def test_cycles_and_unknown_dependencies(self):
        for graph in ({'a':['b'],'b':['a']},{'a':['missing']}):
            with self.assertRaises(ValueError):projects.create('test',dependencies=graph)
    def test_v1_migration_preserves_evidence_without_inventing_snapshots(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'input';source.write_text('original')
            data={'format':projects.LEGACY,'project':{'name':'old'},'artifacts':{'original':{'path':'input','bytes':8,'sha256':projects.sha256(source),'sources':[]}},'stages':{k:{'status':'pending','evidence':[]} for k in projects.DEPENDENCIES}}
            data['stages']['baseline']={'status':'complete','evidence':['original']}
            upgraded=projects.migrate(data,root/'old.json')
            self.assertEqual(upgraded['stages']['baseline']['legacy_status'],'complete')
            self.assertEqual(upgraded['stages']['baseline']['status'],'stale')
            self.assertEqual(upgraded['artifacts']['original']['path'],str(source.resolve()))
    def test_music_workflow_independent_of_translation(self):
        data=projects.create('music','music');self.assertNotIn('translate',data['stages'])

    def test_completed_legacy_history_migrates_without_claiming_new_op_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'input';source.write_text('original')
            old={'format':projects.LEGACY,'project':{'name':'old'},'artifacts':{'original':{'path':'input','bytes':8,'sha256':projects.sha256(source),'sources':[]}},
                 'stages':{name:{'status':'complete','evidence':['original']} for name in projects.DEPENDENCIES}}
            migrated=projects.migrate(old,root/'old.json')
            self.assertTrue(all(stage['status']=='stale' for stage in migrated['stages'].values()))
            self.assertFalse(projects.verify(migrated,root/'new.json')['ready'])
            old['stages']['unpack']['status']='pending'
            with self.assertRaises(ValueError):projects.migrate(old,root/'old.json')

class FontDeploymentTests(unittest.TestCase):
    def config(self, root, skill, values=None, context=None):
        path=root/(skill+'.json')
        dump(path,{'format':run_options.CONFIG_FORMAT,'skill':skill,'options':values or {},'context':context or {}})
        return path

    def test_legacy_mode_and_dual_emulator_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=self.config(root,'build-pc98-fonts',{})
            entry=run_options.resolve(path)['build-pc98-fonts']
            self.assertEqual(entry['options']['font_deployment'],'emulator')
            self.assertEqual(entry['execution_plan']['emulator_font_targets'],['project-selected-target'])
        single=projects.create('old','font',run_options={})
        self.assertEqual(single['stages']['font_verify']['depends_on'],['font'])
        dual=projects.create('dual','font',run_options={'build_both_emulator_fonts':True})
        self.assertEqual(set(dual['stages']['font_verify']['depends_on']),{'font_np2','font_dosbox_x'})
        self.assertNotIn('font_embedded',dual['stages'])

    def test_embedded_static_build_keeps_required_downstream_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=self.config(Path(tmp),'build-pc98-fonts',{'font_deployment':'embedded','allow_runtime_checks':False})
            entry=run_options.resolve(path)['build-pc98-fonts']
            self.assertEqual(entry['execution_plan']['emulator_font_targets'],[])
            self.assertEqual(entry['execution_plan']['runtime_checks'],'skipped-by-request')
        data=projects.create('embedded','localization',run_options={'font_deployment':'embedded','allow_runtime_checks':False})
        self.assertEqual(data['stages']['font_embedded']['depends_on'],['font'])
        self.assertEqual(data['stages']['pack']['depends_on'],['font_embedded'])
        self.assertEqual(data['stages']['parser_verify']['depends_on'],['pack'])
        self.assertNotIn('playtest',data['stages'])
        self.assertIn('playtest',data['project']['omitted_checks'])
        self.assertNotIn('font_np2',data['stages'])
        self.assertNotIn('font_dosbox_x',data['stages'])

    def test_shared_selection_overrides_both_modules_and_binds_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);profile=root/'deployment.json';dump(profile,{'resource':'GAME.FNT','adapter':'project-owned'})
            self.config(root,'build-pc98-fonts',{'font_deployment':'emulator'}, {'deployment_profile':profile.name})
            self.config(root,'build-pc98-release',{'font_deployment':'emulator'}, {'deployment_profile':profile.name})
            project=root/'options.json'
            dump(project,{'format':run_options.PROJECT_FORMAT,
                          'skills':{s:s+'.json' for s in ('build-pc98-fonts','build-pc98-release')},
                          'run_options':{'font_deployment':'embedded','allow_runtime_checks':False}})
            entries=run_options.resolve(project)
            for entry in entries.values():
                self.assertEqual(entry['options']['font_deployment'],'embedded')
                self.assertEqual(entry['context']['deployment_profile']['settings']['resource'],'GAME.FNT')

    def test_invalid_values_and_conflicting_outputs_fail_before_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            for value in (True,None,'both','invalid',1):
                with self.subTest(value=value):
                    path=self.config(Path(tmp),'build-pc98-fonts',{'font_deployment':value})
                    with self.assertRaises(ValueError):run_options.resolve(path)
            path=self.config(Path(tmp),'build-pc98-fonts',{'font_deployment':'embedded','build_both_emulator_fonts':True})
            with self.assertRaisesRegex(ValueError,'build_both_emulator_fonts'):run_options.resolve(path)
        with self.assertRaisesRegex(projects.ManifestError,'build_both_emulator_fonts'):
            projects.create('bad','font',run_options={'font_deployment':'embedded','build_both_emulator_fonts':True})
        for values in ({'font_deployment':False},{'font_deployment':'both'},{'allow_runtime_checks':'false'},{'unknown':True}):
            with self.subTest(values=values),self.assertRaises(ValueError):run_options.validate_run_options(values)

    def test_custom_consumers_and_unrelated_workflows(self):
        graph={'baseline':[],'font':['baseline'],'font_check':['font'],'other':['baseline'],'release':['font_check','other']}
        data=projects.create('custom','font',dependencies=graph,run_options={'font_deployment':'embedded'})
        self.assertEqual(data['stages']['font_check']['depends_on'],['font_embedded'])
        self.assertEqual(data['stages']['other']['depends_on'],['baseline'])
        self.assertEqual(graph['font_check'],['font'])
        disk=projects.create('disk','disk',run_options={'font_deployment':'embedded'})
        self.assertNotIn('font_embedded',disk['stages'])
        invalid={'baseline':[],'font':['baseline'],'font_embedded':['baseline'],'release':['font_embedded']}
        with self.assertRaises(projects.ManifestError):
            projects.create('bad','font',dependencies=invalid,run_options={'font_deployment':'embedded'})
        invalid['font_embedded']=['font']
        with self.assertRaises(projects.ManifestError):projects.create('bad','font',dependencies=invalid,run_options={})
        invalid={'baseline':[],'font':['baseline'],'font_np2':['font'],'release':['font_np2']}
        with self.assertRaises(projects.ManifestError):
            projects.create('bad','font',dependencies=invalid,run_options={'font_deployment':'embedded'})

    def test_cli_configuration_and_project_stage_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=self.config(root,'build-pc98-fonts',{'font_deployment':'embedded'})
            output=root/'not-built'
            result=run(SKILLS/'build-pc98-fonts/scripts/build_wqy_interchange.py',
                       '--map',root/'not-read.json','--out-dir',output,'--config',path,'--show-options')
            shown=json.loads(result.stdout)
            self.assertFalse(shown['execution'])
            self.assertEqual(shown['effective']['options']['font_deployment'],'embedded')
            self.assertFalse(output.exists())
            release=self.config(root,'build-pc98-release',{'workflow':'font','font_deployment':'embedded','allow_runtime_checks':False})
            manifest=root/'manifest.json'
            run(SKILLS/'build-pc98-release/scripts/project_manifest.py','init','--manifest',manifest,
                '--name','fixture','--config',release)
            data=json.loads(manifest.read_text('utf-8'))
            self.assertEqual(data['project']['run_options']['font_deployment'],'embedded')
            self.assertEqual(data['stages']['font_verify']['depends_on'],['font_embedded'])

    def test_embedded_prerequisites_keep_neutral_glyph_dependencies(self):
        graph={'baseline':[],'font':['baseline'],'glyph_coverage':['font'],
               'index':['font','glyph_coverage'],'font_embedded':['font','index'],
               'pack':['font','font_embedded'],'font_verify':['font'],'release':['pack','font_verify']}
        data=projects.create('embedded prerequisites','font',dependencies=graph,
                             run_options={'font_deployment':'embedded','allow_runtime_checks':False})
        self.assertEqual(data['stages']['glyph_coverage']['depends_on'],['font'])
        self.assertEqual(data['stages']['index']['depends_on'],['font','glyph_coverage'])
        self.assertEqual(data['stages']['font_embedded']['depends_on'],['font','index'])
        self.assertEqual(data['stages']['pack']['depends_on'],['font_embedded'])
        self.assertEqual(data['stages']['font_verify']['depends_on'],['font_embedded'])
        self.assertEqual(graph['pack'],['font','font_embedded'])

    def test_embedded_custom_graph_requires_explicit_deployment_without_config(self):
        graph={'baseline':[],'font':['baseline'],'font_embedded':['font'],'release':['font_embedded']}
        with self.assertRaisesRegex(projects.ManifestError,'explicit font_deployment'):
            projects.create('undeclared','font',dependencies=graph)
        legacy=projects.create('legacy','font',dependencies={'baseline':[],'font':['baseline'],'release':['font']})
        self.assertNotIn('font_embedded',legacy['stages'])

    def test_embedded_resource_update_invalidates_only_dependent_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);manifest=root/'project.json'
            graph={'baseline':[],'font':['baseline'],'font_verify':['font'],
                   'audio':['baseline'],'release':['font_verify','audio']}
            data=projects.create('embedded invalidation','font',dependencies=graph,
                                 run_options={'font_deployment':'embedded'})
            paths={}
            for stage in ('baseline','font','font_embedded','font_verify','audio','release'):
                path=root/(stage+'.bin');path.write_bytes(stage.encode());paths[stage]=path
                deps=data['stages'][stage]['depends_on']
                projects.add_artifact(data,manifest,stage,path,deps)
                projects.set_stage(data,manifest,stage,'complete',[stage])
            self.assertTrue(projects.verify(data,manifest)['ready'])
            paths['font_embedded'].write_bytes(b'changed game font and loader')
            projects.add_artifact(data,manifest,'font_embedded',paths['font_embedded'],['font'])
            for stage in ('font_embedded','font_verify','release'):
                self.assertEqual(data['stages'][stage]['status'],'stale')
            for stage in ('baseline','font','audio'):
                self.assertEqual(data['stages'][stage]['status'],'complete')
            self.assertFalse(projects.verify(data,manifest)['ready'])


class FontReleaseTests(unittest.TestCase):
    def fixture_font(self,root,multi=False):
        font_root=SKILLS/'build-pc98-fonts'
        profile=sources.wqy_profile(font_root)
        if multi:
            fixtures = Path(os.environ.get('PC98_TEST_FIXTURES', SKILLS.parent/'tests'/'fixtures'))
            extra = fixtures/'fonts'/'boutique9'
            font=extra/'BoutiqueBitmap9x9.ttf';license=extra/'OFL-BoutiqueBitmap9x9.txt'
            self.assertTrue(font.is_file() and license.is_file(), 'bundled licensed font fixture is required')
            profile['sources'].append({'id':'small','path':str(font),'sha256':sources.sha(font),'font_size':10,'license':'LicenseRef-BoutiqueBitmap9x9-Upstream','license_files':[{'path':str(license),'sha256':sources.sha(license)}],'notice':'Unmodified BoutiqueBitmap9x9 source used for an explicit test glyph.'})
            profile['glyph_sources']={'日':'small'}
        profile_path=dump(root/'sources.json',profile)
        layout=FontLayout('test',16,64,16,16,16,16,0,0,0,0,0x30,0x30,0x21,0x24,'shift_jis')
        mapping,_=build_font_map('中日',layout)
        map_path=dump(root/'map.json',mapping.to_data())
        return profile_path,map_path,mapping
    def test_stable_map_and_source_pixels(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);profile,map_path,mapping=self.fixture_font(root)
            extended,_=build_font_map('中文日',mapping.layout,existing=mapping)
            self.assertEqual(extended.char_to_bytes['中'],mapping.char_to_bytes['中'])
            report=fonts.build(profile,map_path,root/'first')
            fonts.build(profile,map_path,root/'second')
            for name in ('glyphs.bin','glyphs.json','atlas.png'):self.assertEqual((root/'first'/name).read_bytes(),(root/'second'/name).read_bytes())
            run(SKILLS/'build-pc98-fonts'/'scripts'/'build_wqy_interchange.py','--map',map_path,'--out-dir',root/'legacy')
            self.assertEqual((root/'first'/'glyphs.bin').read_bytes(),(root/'legacy'/'pc98-wqy-glyph-interchange.bin').read_bytes())
            self.assertEqual(report['entries'][0]['source_id'],'wqy')
    def test_multiple_sources_and_source_hash_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);profile,map_path,_=self.fixture_font(root,True)
            report=fonts.build(profile,map_path,root/'multi')
            self.assertEqual([e['source_id'] for e in report['entries']],['wqy','small'])
            data=tm.read_json(profile);data['sources'][1]['sha256']='0'*64;dump(profile,data)
            with self.assertRaises(ValueError):fonts.build(profile,map_path,root/'bad')
    def test_missing_glyph_and_overflow_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);profile,map_path,mapping=self.fixture_font(root)
            changed,_=build_font_map(['\U0001F680'],mapping.layout)
            dump(map_path,changed.to_data())
            with self.assertRaises(ValueError):fonts.build(profile,map_path,root/'missing')
            dump(map_path,mapping.to_data());data=tm.read_json(profile);data['sources'][0]['x_offset']=100;dump(profile,data)
            with self.assertRaises((ValueError,FontToolError)):fonts.build(profile,map_path,root/'overflow')
    def test_multisource_archive_reproducible_and_extract_rebuild(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);profile,map_path,_=self.fixture_font(root,True);fonts.build(profile,map_path,root/'glyphs')
            script=SKILLS/'build-pc98-release'/'scripts'/'package_gpl_release.py'
            for name in ('a.zip','b.zip'):
                run(script,'package','--profile',profile,'--map',map_path,'--interchange-dir',root/'glyphs','--out',root/name)
            self.assertEqual((root/'a.zip').read_bytes(),(root/'b.zip').read_bytes())
            with zipfile.ZipFile(root/'a.zip') as archive:
                names=archive.namelist();archive.extractall(root/'解压 空格')
            release=root/'解压 空格'/names[0].split('/')[0]
            self.assertIn('LicenseRef-BoutiqueBitmap9x9-Upstream',(release/'NOTICE.txt').read_text(encoding='utf-8'))
            run(release/'source'/'scripts'/'build_font_interchange.py','build','--profile',release/'source'/'font-sources.json','--map',release/'source'/'font-map.json','--out-dir',root/'rebuilt')
            self.assertEqual((root/'rebuilt'/'glyphs.bin').read_bytes(),(release/'dist'/'glyphs.bin').read_bytes())
            run(release/'source'/'package_gpl_release.py','package','--release-root',release,'--out',root/'repacked.zip')
            self.assertEqual((root/'a.zip').read_bytes(),(root/'repacked.zip').read_bytes())

if __name__=='__main__':unittest.main()
