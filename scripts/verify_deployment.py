"""Real HTTP deployment smoke test. Stores only synthetic IDs and removes its own accounts."""
import argparse
import io
import json
import time
import uuid
from pathlib import Path

import httpx
from docx import Document

parser = argparse.ArgumentParser()
parser.add_argument('--url', default='http://127.0.0.1:8095')
parser.add_argument('--state', default='data/deployment-test.json')
parser.add_argument('--verify-restart', action='store_true')
args = parser.parse_args()
state_path = Path(args.state)
client = httpx.Client(base_url=args.url, timeout=40)


def call(method, path, **kwargs):
    response = client.request(method, '/api' + path, **kwargs)
    response.raise_for_status()
    return response.json()


def wait(run_id):
    for _ in range(90):
        run = call('GET', '/agents/workflow/' + run_id)
        if run['status'] == 'failed':
            raise AssertionError(run)
        if run['status'] == 'completed':
            return run
        time.sleep(.5)
    raise AssertionError('Workflow timed out')


if args.verify_restart:
    data = json.loads(state_path.read_text())
    auth = call('POST', '/auth/login', json={'email': data['email'], 'password': data['password']})
    client.headers['Authorization'] = 'Bearer ' + auth['access_token']
    assert call('GET', '/profile')['headline'] == 'Deployment verification candidate'
    assert call('GET', '/jobs/' + data['job_id'])['match']['skills']
    applications = call('GET', '/applications')
    assert applications[0]['status'] == 'Interview' and applications[0]['notes'] == 'Restart persistence verification'
    assert call('GET', '/agents/workflow/' + data['run_id'])['status'] == 'completed'
    assert call('GET', '/learning/roadmap')[0]['modules']
    assert call('DELETE', '/auth/me')['ok']
    state_path.unlink()
    print('PostgreSQL restart persistence verified; synthetic deployment account deleted.')
else:
    email = 'deployment-' + uuid.uuid4().hex + '@example.com'
    password = uuid.uuid4().hex + '!'
    auth = call('POST', '/auth/register', json={'name': 'Synthetic Deployment Test', 'email': email, 'password': password})
    client.headers['Authorization'] = 'Bearer ' + auth['access_token']
    call('PUT', '/profile', json={'name': 'Synthetic Deployment Test', 'headline': 'Deployment verification candidate', 'skills': ['Python'], 'target_roles': ['Backend Developer']})
    doc = Document()
    for line in ['Synthetic Deployment Test', 'deployment@example.com', 'Projects', 'Built a Python API and tested SQL queries.', 'Skills', 'Python, SQL']:
        doc.add_paragraph(line)
    stream = io.BytesIO()
    doc.save(stream)
    upload = call('POST', '/resumes/upload', files={'file': ('synthetic.docx', stream.getvalue(), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')})
    wait(upload['workflow_id'])
    job = call('POST', '/jobs/import', json={'title': 'Backend Developer', 'company': 'Synthetic Deployment Employer', 'location': 'Remote', 'description': 'Build Python APIs, write SQL queries, and deploy containers with Docker.', 'required_skills': ['Python', 'SQL', 'Docker']})
    run = wait(job['workflow_id'])
    assert [event['agent'] for event in run['events']] == ['discovery', 'skill_gap', 'learning']
    assert call('GET', '/jobs/' + job['id'])['match']['missing'] == ['Docker']
    application = call('POST', '/applications', json={'job_id': job['id']})
    for _ in range(90):
        applications = call('GET', '/applications')
        if applications[0]['materials']:
            break
        time.sleep(.5)
    assert applications[0]['materials']['cover_letter']
    call('PUT', '/applications/' + application['id'], json={'status': 'Interview', 'notes': 'Restart persistence verification'})
    assert call('GET', '/settings')['database'] == 'PostgreSQL'
    assert call('GET', '/dashboard/overview')['counts']['jobs'] == 1
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({'email': email, 'password': password, 'job_id': job['id'], 'run_id': job['workflow_id']}))
    print('PostgreSQL resume -> matching -> roadmap -> application workflow passed. Ready for restart verification.')
