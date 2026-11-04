import asyncio


async def bounded_probe(operation,label,seconds):
    try:
        return await asyncio.wait_for(operation,timeout=seconds)
    except TimeoutError as error:
        raise TimeoutError(f'{label} exceeded {seconds} seconds; validation is incomplete') from error
