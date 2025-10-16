import os
import asyncio
from openai import OpenAI
from dotenv import load_dotenv
from contextlib import AsyncExitStack
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
import json

# 加载.env文件

load_dotenv()

# 获取环境变量
base_url = os.getenv("BASE_URL")
model = os.getenv("MODEL")
api_key = os.getenv("API_KEY")
# print(base_url, model, api_key)

class MCPClient:
    def __init__(self):
        self.exit_stack = AsyncExitStack()
        self.openai_api_key = api_key
        self.base_url = base_url
        self.model = model
        if not self.openai_api_key or not self.base_url or not self.model:
            raise ValueError("Missing required environment variables")
        self.client = OpenAI(api_key=self.openai_api_key, base_url=self.base_url)
    
    async def __aexit__(self, exc_type, exc_value, traceback):
        """退出上下文时清理所有资源"""
        # 1. 先关闭同步 HTTP 客户端
        try:
            if hasattr(self, 'client') and self.client is not None:
                self.client.close()
                print("[OK] OpenAI 客户端已关闭")
        except Exception as e:
            print(f"[WARNING] 关闭 OpenAI 客户端时出错: {e}")
        
        # 2. 再清理异步资源（MCP 连接）
        try:
            await self.exit_stack.aclose()
            print("[OK] MCP 连接已关闭")
        except Exception as e:
            print(f"[WARNING] 关闭 MCP 连接时出错: {e}")
        
    async def __aenter__(self):
        return self



    async def process_query(self, query: str) -> str:
        # 调用 OpenAI API 处理查询
        # 1. 先获取 MCP session 支持的工具列表
        # 2. 组装 tools 信息传递至 OpenAI
        # 3. 基于用户 query 生成对话 messages，并进行推理
        # 4. 如果大模型要求调用函数工具，则执行调用后续内容
        # 5. 返回对话内容，或错误信息
        messages = [{
            "role": "system", 
            "content": """你是一个智能助手，可以帮助用户操作文件系统。

                    重要规则：
                    1. 当用户要求写入特定内容时，必须完全按照用户提供的原文逐字写入，不得修改任何字符
                    2. 请仔细检查并保留用户输入的原文，确保每个字都准确无误
                    3. 特别注意中文内容，不要改变、替换或简化任何字词"""
            },
                {"role": "user", "content": query} ]
    
        # 
        try:
            # 1. 获取 MCP session 支持的工具列表
            reponse = await self.session.list_tools()
            available_tools = [{
                'type': 'function',
                'function':{
                    'name': tool.name,                   # 工具名
                    'description': tool.description,     # 工具描述
                    'parameters': tool.inputSchema      # 工具参数定义
                }
            } for tool in reponse.tools]
            # print("支持的工具：", available_tools)

            # # 2. 传递工具信息给 OpenAI，生成新的 chat 对话
            # reponse = await self.client.chat.completions.create(
            #     model=self.model,
            #     messages=messages,
            #     tools=available_tools
            # )
            # 2. 传递工具信息给 OpenAI，生成新的 chat 对话
            # 使用 run_in_executor 包装同步调用
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=available_tools
                )
            )

            content = response.choices[0]

            # 3. 检查大模型是否要求调用工具
            if content.finish_reason == "tool_calls":
                # 取出工具调用信息
                tool_call = content.message.tool_calls[0]
                tool_name = tool_call.function.name                 # 工具名称
                tool_args = json.loads(tool_call.function.arguments) # 工具参数
                print("调用工具：", tool_name, tool_args)

                # 4. 实际调用 MCP 工具
                result = await self.session.call_tool(tool_name, tool_args)

                # 5. 将大模型消息与工具调用结果加入 messages 对话历史
                messages.append(content.message.model_dump())
                messages.append({
                    "role": "tool", 
                    "content": result.content[0].text,
                    "tool_call_id": tool_call.id
                })
                # print("messages：",messages)

                # 6. 再次请求大模型，获取最终回复
                # reponse = await self.client.chat.completions.create(
                #     model=self.model,
                #     messages=messages,
                #     tools=available_tools
                # )
                # 2. 传递工具信息给 OpenAI，生成新的 chat 对话
            # 使用 run_in_executor 包装同步调用
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=available_tools
                )
            )

           
            # 7. 返回最终对话内容
            return response.choices[0].message.content

        except Exception as e:
            print(f"Error processing query: {e}")   # 打印错误信息
            return f"Error: {e}"                    # 返回错误信息

    async def chat_loop(self):
        """聊天循环"""
        print("欢迎使用智能助手，输入'exit'退出")
        while True:
            try:
                query = input("You: ")
                if query.lower() == "exit":
                    print("再见！")
                    break
                response = await self.process_query(query)
                print(f"Assistant: {response}")
            except Exception as e:
                print(f"Error: {e}")
    async def clean(self):
        """清理资源"""
        await self.exit_stack.aclose()  

    async def connect_to_server(self,server_url: str):
        """连接MCP服务器"""
        is_python = server_url.endswith(".py")
        is_js = server_url.endswith(".js")
        if not os.path.isabs(server_url):
            server_url = os.path.abspath(server_url)
        if is_python:  # pyright: ignore[reportUndefinedVariable]
            command = "uv"
            args = ["run", server_url]
        else:
            command = "node"
            args = [server_url]

        server_params = StdioServerParameters(command=command, args=args, env=None)
        # 启动MCP服务器，并建立通信
        stdio_transport = await self.exit_stack.enter_async_context(stdio_client(server_params))
        # 创建MCP客户端会话
        self.stdio,self.write=stdio_transport
        self.session = await self.exit_stack.enter_async_context(ClientSession(self.stdio,self.write))
        # 连接到服务器
        await self.session.initialize()
        # return self.session
    async def list_tools(self):
        """列出MCP服务器中的工具"""
        response = await self.session.list_tools()
        tools = response.tools
        print("已经连接服务器，支持的工具如下：",[tool.name for tool in tools])
     
      
async def main():
    async with MCPClient() as client:
        # __aenter__ 被调用，client = self
      
        await client.connect_to_server("mcp_server.py")
        await client.list_tools()
        await client.chat_loop()
    # __aexit__ 被自动调用，清理资源

if __name__ == "__main__":
    asyncio.run(main())

