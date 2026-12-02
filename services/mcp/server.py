import os
import httpx
from mcp.server.fastmcp import FastMCP
API_URL = os.getenv('SONIQ_API_URL', 'http://api:8000').rstrip('/')
TOKEN = os.getenv('SONIQ_MCP_TOKEN', '')
mcp = FastMCP('SONIQ AI Audio Studio')
def headers(): return {'Authorization': 'Bearer ' + TOKEN} if TOKEN else {}
async def request(method: str, path: str, **kwargs):
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.request(method, API_URL + path, headers=headers(), **kwargs)
        response.raise_for_status(); return response.json()
@mcp.tool()
async def create_project(name: str) -> dict:
    '''Create a SONIQ project for audio assets and processing jobs.'''
    return await request('POST', '/v1/projects', json={'name': name})
@mcp.tool()
async def list_projects() -> list:
    '''List projects available to this authenticated SONIQ instance.'''
    return await request('GET', '/v1/projects')
@mcp.tool()
async def list_assets(project_id: str) -> list:
    '''List uploaded audio assets in a project.'''
    return await request('GET', '/v1/projects/' + project_id + '/assets')
@mcp.tool()
async def analyze_audio(project_id: str, asset_id: str) -> dict:
    '''Queue technical and signal analysis for an uploaded audio asset.'''
    return await request('POST', '/v1/projects/' + project_id + '/assets/' + asset_id + '/analyze')
@mcp.tool()
async def separate_audio(project_id: str, asset_id: str) -> dict:
    '''Queue source separation; the result contains registered stem assets when complete.'''
    return await request('POST', '/v1/projects/' + project_id + '/assets/' + asset_id + '/separate')
@mcp.tool()
async def get_job(job_id: str) -> dict:
    '''Get status and result for an asynchronous SONIQ processing job.'''
    return await request('GET', '/v1/jobs/' + job_id)
if __name__ == '__main__': mcp.run(transport=os.getenv('MCP_TRANSPORT', 'stdio'))
