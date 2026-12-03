import os
import httpx
from mcp.server.fastmcp import FastMCP

IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
# Vercel injects SONIQ_API_URL through the service binding. Keep the Docker
# hostname only as a local Compose fallback; never silently use it in Vercel.
API_URL = os.getenv("SONIQ_API_URL") or ("" if IS_VERCEL else "http://api:8000")
API_URL = API_URL.rstrip("/")
TOKEN = os.getenv("SONIQ_MCP_TOKEN", "")
mcp = FastMCP('SONIQ AI Audio Studio')


def headers():
    return {'Authorization': 'Bearer ' + TOKEN} if TOKEN else {}


async def request(method: str, path: str, **kwargs):
    if not API_URL:
        raise RuntimeError("SONIQ_API_URL is required; configure the Vercel API service binding")
    if IS_VERCEL and not TOKEN:
        raise RuntimeError("SONIQ_MCP_TOKEN must be configured for the deployed MCP service")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.request(method, API_URL + path, headers=headers(), **kwargs)
        response.raise_for_status()
        return response.json()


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
async def process_audio(
    project_id: str,
    asset_id: str,
    highpass_hz: float | None = None,
    compressor_threshold_db: float | None = None,
    compressor_ratio: float = 2.5,
    attack_ms: float = 10.0,
    release_ms: float = 100.0,
    makeup_gain_db: float = 0.0,
    peak_target_dbfs: float | None = None,
) -> dict:
    '''Queue a non-destructive WAV render using explicitly supplied DSP settings.

    The source asset is preserved. This is a starter cleanup chain, not automatic mastering.
    '''
    payload = {
        'highpass_hz': highpass_hz,
        'compressor_threshold_db': compressor_threshold_db,
        'compressor_ratio': compressor_ratio,
        'attack_ms': attack_ms,
        'release_ms': release_ms,
        'makeup_gain_db': makeup_gain_db,
        'peak_target_dbfs': peak_target_dbfs,
    }
    return await request(
        'POST',
        '/v1/projects/' + project_id + '/assets/' + asset_id + '/process',
        json=payload,
    )


@mcp.tool()
async def separate_audio(project_id: str, asset_id: str) -> dict:
    '''Queue source separation; the result contains registered stem assets when complete.'''
    return await request('POST', '/v1/projects/' + project_id + '/assets/' + asset_id + '/separate')


@mcp.tool()
async def mixdown_audio(
    project_id: str,
    source_asset_id: str,
    stems: list[dict],
    peak_target_dbfs: float | None = -1.0,
) -> dict:
    '''Queue a non-destructive mixdown from registered project stem assets.

    Each stem item contains asset_id, optional gain_db (-60..12), and optional muted.
    The result is a new WAV asset; source and stem files are preserved.
    '''
    return await request(
        'POST',
        '/v1/projects/' + project_id + '/mixdowns',
        json={
            'source_asset_id': source_asset_id,
            'stems': stems,
            'peak_target_dbfs': peak_target_dbfs,
        },
    )


@mcp.tool()
async def list_project_jobs(project_id: str) -> list:
    '''List recent analysis, separation, processing and mixdown jobs for a project.'''
    return await request('GET', '/v1/projects/' + project_id + '/jobs')


@mcp.tool()
async def get_job(job_id: str) -> dict:
    '''Get status and result for an asynchronous SONIQ processing job.'''
    return await request('GET', '/v1/jobs/' + job_id)


if __name__ == '__main__':
    mcp.run(transport=os.getenv('MCP_TRANSPORT', 'stdio'))
