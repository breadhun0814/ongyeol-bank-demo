from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, re, subprocess, sys, time

work = Path(__file__).resolve().parent
source = work / 'ongyeol-bank-navigation-2026-11-30'
clone = work / 'ongyeol-bank-github-2026-11-30'
output = work / '2026-11-30-github-clone-results.json'
assert not clone.exists() and not output.exists(), 'Use fresh clone/report paths.'
expected = '298e7af5a3656bb9b4f514685acc10c2fbd4cb96'
env = os.environ.copy()
for name in ['BANK_URL', 'BANK_DB', 'BANK_PLAYWRIGHT', 'BANK_TEST_AI_MODE', 'BANK_AI_MODE']:
    env.pop(name, None)
env.update({'PYTHONIOENCODING': 'utf-8', 'BANK_PYTHON': str(work/'bank-clean-python-2026-11-27/.venv/Scripts/python.exe'),
            'BANK_CHROME': r'C:\Program Files\Google\Chrome\Application\chrome.exe', 'BANK_TEST_AI_MODE': 'off', 'BANK_AI_TIMEOUT': '45'})
report = {'startedAt': datetime.now(timezone.utc).isoformat(), 'passed': False, 'phase': 'cloning', 'commit': expected,
          'scope': 'Authenticated fresh clone from private GitHub main on the same Windows PC. Existing isolated Python/Chrome/Ollama reused; pnpm offline cache installed into new node_modules. Synthetic owned test DBs, not original user DB or another physical PC.',
          'reusedPython': env['BANK_PYTHON'], 'aiTimeoutSeconds': 45, 'checks': []}
def save(): output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')
def run(name, command, cwd=clone, timeout=240):
    report['phase'] = name; save(); start = time.monotonic()
    log = work / ('2026-11-30-github-clone-'+name+'.log')
    assert not log.exists()
    with log.open('wb') as stream:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
    text = log.read_text(encoding='utf-8', errors='replace')
    report['checks'].append({'id': name, 'exitCode': result.returncode, 'passed': result.returncode==0, 'seconds': round(time.monotonic()-start, 3), 'log': log.name})
    save(); print(f'{name}: exit {result.returncode} / {time.monotonic()-start:.1f}s', flush=True)
    if name == 'python-focused':
        match = re.search(r'(\d+) passed', text)
        report['pythonFocusedTests'] = int(match[1]) if match else None
    assert result.returncode == 0, text[-5000:]

try:
    run('clone', ['git','clone','https://github.com/breadhun0814/ongyeol-bank-demo.git',str(clone)], cwd=work)
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=clone).decode().strip() == expected
    assert subprocess.check_output(['git','status','--porcelain'],cwd=clone) == b''
    initial_absent = {name: not (clone/name).exists() for name in ['.venv','node_modules','dist','ai-cache','bank-api.sqlite','bank.sqlite']}
    assert all(initial_absent.values()); report['initialRuntimeAbsent'] = initial_absent
    fingerprint = lambda: json.loads(subprocess.check_output(['node','-e',"console.log(JSON.stringify(require('./scripts/source-fingerprint.cjs').fingerprint(process.cwd())))"],cwd=clone))
    report['sourceFingerprint'] = fingerprint()
    assert report['sourceFingerprint']['value'] == 'c97c98e7519bf59e2a689609826a190ca5b2416923a0c130f41d78bcd02b1dd0'
    run('pnpm-install', ['cmd','/c','pnpm','install','--offline','--frozen-lockfile'])
    run('python-focused', [env['BANK_PYTHON'],'-m','pytest','-q','tests/test_extra_card_closure.py','tests/test_savings_link.py','tests/test_schedule_management.py','tests/test_navigation.py'])
    for name, script, args in [
        ('smoke','smoke.cjs',[]), ('navigation','tests/navigation-ui.cjs',[]),
        ('savings-link','tests/savings-link-ui.cjs',[]), ('schedule-management','tests/schedule-management-ui.cjs',[]),
        ('extra-card-closure','tests/extra-card-closure-ui.cjs',[]),
        ('savings-restart','scripts/check-savings-link-restart.cjs',[]),
        ('schedule-restart','scripts/check-schedule-management-restart.cjs',[]),
        ('local-ai','tests/local-ai-ui.cjs',[]), ('product-ai','scripts/check-product-ai.cjs',[]),
    ]: run(name, ['node',script,*args])
    report['finishedSourceFingerprint'] = fingerprint()
    assert report['finishedSourceFingerprint'] == report['sourceFingerprint']
    assert subprocess.check_output(['git','status','--porcelain'],cwd=clone) == b''
    report['gitCleanAfterChecks'] = True
    original = work/'ongyeol-bank-demo/bank-api.sqlite'
    report['protectedOriginalDBSHA256'] = hashlib.sha256(original.read_bytes()).hexdigest()
    assert report['protectedOriginalDBSHA256'] == '16bae3d5e0a816fa43c537545e7a98105691d8382a5803d6c299cb6d5a412d77'
    report['passed'] = True; report['phase'] = 'complete'
except Exception as error:
    report['phase'] = 'failed'; report['error'] = str(error)
    raise
finally:
    report['finishedAt'] = datetime.now(timezone.utc).isoformat(); save()
print(json.dumps({k:v for k,v in report.items() if k!='checks'},ensure_ascii=False),flush=True)
