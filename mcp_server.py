from mcp.server.fastmcp import FastMCP
import os

mcp = FastMCP("filesystem")

@mcp.tool()
async def read_file(path: str) -> str:

    with open(path, "r",encoding="utf-8") as file:
        return file.read()

@mcp.tool()
async def write_file(path: str, content: str) -> str:
    with open(path, "w",encoding="utf-8") as file:
        file.write(content)
    return "File written successfully"

@mcp.tool()
async def list_files(path: str) -> list[str]:
    return os.listdir(path)
@mcp.tool()
async def create_file(path: str, content: str) -> str:
    with open(path, "w",encoding="utf-8") as file:
        file.write(content)
    return "File created successfully"
@mcp.tool()
async def delete_file(path: str) -> str:
    os.remove(path)
    return "File deleted successfully"
@mcp.tool()
async def rename_file(path: str, new_path: str) -> str:
    os.rename(path, new_path)
    return "File renamed successfully"
# Add a dynamic greeting resource
@mcp.resource("greeting://{name}")
def get_greeting(name: str) -> str:
    """Get a personalized greeting"""
    return f"Hello, {name}!"

if __name__ == "__main__":
    print("MCP server is running...")
    mcp.run(transport="stdio")