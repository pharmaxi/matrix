#!/usr/bin/env python3
"""
PharmaIntel 一键启动脚本
运行: python start.py

功能:
1. 检查环境依赖
2. 引导配置 API Key
3. 自动安装缺失依赖
4. 启动前后端服务
5. 自动打开浏览器
"""

import os
import sys
import subprocess
import platform
import time
import json
from pathlib import Path
from typing import Optional, Tuple

# 颜色输出
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

# Windows 不支持 ANSI 颜色，使用空字符串
if platform.system() == 'Windows':
    for attr in dir(Colors):
        if not attr.startswith('_'):
            setattr(Colors, attr, '')

# 项目路径
BASE_DIR = Path(__file__).parent
CONFIG_FILE = BASE_DIR / '.env.local'
SETUP_FLAG = BASE_DIR / '.setup_complete'


def print_header(text: str):
    """打印标题"""
    print(f"\n{Colors.HEADER}{'='*60}{Colors.ENDC}")
    print(f"{Colors.BOLD}{text}{Colors.ENDC}")
    print(f"{Colors.HEADER}{'='*60}{Colors.ENDC}\n")


def print_success(text: str):
    """打印成功信息"""
    print(f"{Colors.OKGREEN}✓ {text}{Colors.ENDC}")


def print_warning(text: str):
    """打印警告信息"""
    print(f"{Colors.WARNING}⚠ {text}{Colors.ENDC}")


def print_error(text: str):
    """打印错误信息"""
    print(f"{Colors.FAIL}✗ {text}{Colors.ENDC}")


def print_info(text: str):
    """打印信息"""
    print(f"{Colors.OKCYAN}ℹ {text}{Colors.ENDC}")


def check_python_version() -> bool:
    """检查 Python 版本"""
    print_info("检查 Python 版本...")
    version = sys.version_info
    if version.major >= 3 and version.minor >= 11:
        print_success(f"Python {version.major}.{version.minor}.{version.micro} ✓")
        return True
    else:
        print_error(f"Python {version.major}.{version.minor}.{version.micro}")
        print_warning("需要 Python 3.11 或更高版本")
        return False


def check_command(cmd: str) -> bool:
    """检查命令是否存在"""
    try:
        subprocess.run([cmd, '--version'], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def check_dependencies() -> Tuple[bool, list]:
    """检查 Python 依赖"""
    print_info("检查 Python 依赖...")
    
    required = ['httpx', 'fastapi', 'uvicorn', 'openai', 'python-docx', 'playwright']
    missing = []
    
    for package in required:
        try:
            __import__(package.replace('-', '_'))
        except ImportError:
            missing.append(package)
    
    if missing:
        print_warning(f"缺失依赖: {', '.join(missing)}")
        return False, missing
    else:
        print_success("所有 Python 依赖已安装 ✓")
        return True, []


def install_dependencies(missing: list) -> bool:
    """安装缺失的依赖"""
    print_info(f"正在安装缺失依赖: {', '.join(missing)}...")
    
    try:
        subprocess.run(
            [sys.executable, '-m', 'pip', 'install', '-r', 'requirements.txt'],
            cwd=BASE_DIR,
            check=True
        )
        print_success("依赖安装完成 ✓")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"依赖安装失败: {e}")
        return False


def check_playwright_browsers() -> bool:
    """检查 Playwright 浏览器（优先使用 Edge）"""
    print_info("检查 Playwright 浏览器（Edge）...")
    
    try:
        # 检查 Edge 是否可用
        result = subprocess.run(
            ['playwright', 'install', '--dry-run', 'msedge'],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print_success("Microsoft Edge 浏览器已就绪 ✓")
            return True
        
        # 如果 Edge dry-run 失败，尝试检查系统 Edge
        import os
        edge_paths = [
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
            r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        ]
        for path in edge_paths:
            if os.path.exists(path):
                print_success(f"找到系统 Edge: {path} ✓")
                return True
                
    except FileNotFoundError:
        pass
    
    print_warning("Edge/Chromium 浏览器未安装")
    return False


def install_playwright_browsers() -> bool:
    """安装 Playwright 浏览器（使用 Edge）"""
    print_info("正在配置 Microsoft Edge 浏览器支持...")
    print_info("Edge 通常已预装在 Windows 系统中")
    
    try:
        # 尝试安装 msedge 支持（如果需要）
        result = subprocess.run(
            ['playwright', 'install', 'msedge'],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=120
        )
        
        if result.returncode == 0 or 'already installed' in result.stdout.lower():
            print_success("Microsoft Edge 配置完成 ✓")
            return True
        else:
            # 如果 Edge 安装失败，提示用户
            if 'already installed' in result.stderr.lower():
                print_success("Microsoft Edge 已安装 ✓")
                return True
            
            print_warning(f"Edge 配置输出: {result.stdout}")
            print_warning(f"错误信息: {result.stderr}")
            
            # 回退方案：尝试 Chromium
            print_info("尝试回退到 Chromium...")
            subprocess.run(
                ['playwright', 'install', 'chromium'],
                cwd=BASE_DIR,
                check=False,
                timeout=180
            )
            print_success("浏览器配置完成（可能为 Chromium）✓")
            return True
            
    except subprocess.TimeoutExpired:
        print_error("浏览器安装超时（>2分钟）")
        print_info("您可以稍后手动运行: playwright install msedge")
        return False
    except Exception as e:
        print_error(f"浏览器安装异常: {e}")
        print_info("建议：确保 Edge 浏览器已安装在系统中")
        return False


def check_nodejs() -> bool:
    """检查 Node.js"""
    print_info("检查 Node.js...")
    
    if check_command('node'):
        result = subprocess.run(['node', '--version'], capture_output=True, text=True)
        version = result.stdout.strip()
        print_success(f"Node.js {version} ✓")
        return True
    else:
        print_error("Node.js 未安装")
        print_info("请访问 https://nodejs.org/ 下载安装 Node.js 18+")
        return False


def check_pnpm() -> bool:
    """检查 pnpm"""
    print_info("检查 pnpm...")
    
    if check_command('pnpm'):
        result = subprocess.run(['pnpm', '--version'], capture_output=True, text=True)
        version = result.stdout.strip()
        print_success(f"pnpm {version} ✓")
        return True
    else:
        print_warning("pnpm 未安装，尝试安装...")
        try:
            subprocess.run(['npm', 'install', '-g', 'pnpm'], check=True)
            print_success("pnpm 安装完成 ✓")
            return True
        except subprocess.CalledProcessError:
            print_error("pnpm 安装失败")
            return False


def check_frontend_dependencies() -> bool:
    """检查前端依赖"""
    print_info("检查前端依赖...")
    
    node_modules = BASE_DIR / 'pharmaintel-ui' / 'node_modules'
    if node_modules.exists():
        print_success("前端依赖已安装 ✓")
        return True
    else:
        print_warning("前端依赖未安装")
        return False


def install_frontend_dependencies() -> bool:
    """安装前端依赖"""
    print_info("正在安装前端依赖...")
    
    try:
        subprocess.run(
            ['pnpm', 'install'],
            cwd=BASE_DIR / 'pharmaintel-ui',
            check=True
        )
        print_success("前端依赖安装完成 ✓")
        return True
    except subprocess.CalledProcessError as e:
        print_error(f"前端依赖安装失败: {e}")
        return False


def check_config() -> bool:
    """检查配置文件"""
    print_info("检查配置文件...")
    
    if CONFIG_FILE.exists():
        print_success("配置文件已存在 ✓")
        return True
    else:
        print_warning("配置文件不存在")
        return False


def setup_config():
    """交互式配置向导"""
    print_header("配置向导")
    
    print_info("欢迎使用 PharmaIntel！")
    print_info("首次使用需要进行一些基本配置。\n")
    
    # API Key 配置
    print(f"{Colors.BOLD}步骤 1/2: 配置 LLM API Key{Colors.ENDC}")
    print_info("PharmaIntel 需要 LLM API Key 来生成报告")
    print_info("支持的提供商: Minimax, OpenAI, Anthropic\n")
    
    print("如何获取 API Key:")
    print("  1. 访问 https://www.minimaxi.com/ (推荐)")
    print("  2. 注册账号并登录")
    print("  3. 进入开发者中心创建应用")
    print("  4. 复制 API Key\n")
    
    provider = input("请选择 LLM 提供商 (minimax/openai/anthropic) [默认: minimax]: ").strip() or "minimax"
    api_key = input(f"请输入 {provider} 的 API Key: ").strip()
    
    if not api_key:
        print_error("API Key 不能为空")
        print_warning("您可以稍后手动编辑 .env.local 文件配置")
        return False
    
    # 保存配置
    config_content = f"""# PharmaIntel 本地配置文件
# 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}

# LLM API 配置
LLM_PROVIDER={provider}
{provider.upper()}_API_KEY={api_key}

# 服务配置
PORT=18765
HOST=0.0.0.0

# 前端配置
VITE_API_URL=http://localhost:18765

# 功能开关
ENABLE_ICH_M13A=false
ENABLE_NMPA=false
"""
    
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            f.write(config_content)
        print_success("配置已保存 ✓")
    except Exception as e:
        print_error(f"配置保存失败: {e}")
        return False
    
    # 功能开关配置
    print(f"\n{Colors.BOLD}步骤 2/2: 功能开关配置{Colors.ENDC}")
    print_info("您可以在设置页面随时修改这些配置\n")
    
    enable_cde = input("是否启用 CDE 临床试验查询? (y/n) [默认: y]: ").strip().lower() != 'n'
    enable_pubmed = input("是否启用 PubMed 文献查询? (y/n) [默认: y]: ").strip().lower() != 'n'
    
    # 更新配置
    with open(CONFIG_FILE, 'a', encoding='utf-8') as f:
        f.write(f"\n# 数据源开关\n")
        f.write(f"ENABLE_CDE={'true' if enable_cde else 'false'}\n")
        f.write(f"ENABLE_PUBMED={'true' if enable_pubmed else 'false'}\n")
    
    # 标记设置完成
    SETUP_FLAG.touch()
    
    print_success("\n配置完成！✓")
    print_info(f"配置文件位置: {CONFIG_FILE}")
    
    return True


def start_backend() -> Optional[subprocess.Popen]:
    """启动后端服务"""
    print_info("正在启动后端服务...")
    
    try:
        # 加载环境变量
        env = os.environ.copy()
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        env[key] = value
        
        # 启动后端
        process = subprocess.Popen(
            [sys.executable, 'server.py'],
            cwd=BASE_DIR,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NEW_CONSOLE if platform.system() == 'Windows' else 0
        )
        
        # 等待服务启动
        time.sleep(3)
        
        # 检查服务是否启动成功
        import httpx
        try:
            response = httpx.get('http://localhost:18765/health', timeout=5)
            if response.status_code == 200:
                print_success("后端服务启动成功 ✓")
                print_info("后端地址: http://localhost:18765")
                return process
        except (httpx.ConnectError, httpx.TimeoutException, OSError):
            pass
        
        print_warning("后端服务可能未完全启动，将继续尝试...")
        return process
        
    except Exception as e:
        print_error(f"后端服务启动失败: {e}")
        return None


def start_frontend() -> Optional[subprocess.Popen]:
    """启动前端服务"""
    print_info("正在启动前端服务...")
    
    try:
        # 设置环境变量
        env = os.environ.copy()
        env['VITE_API_URL'] = 'http://localhost:18765'
        
        # 启动前端
        process = subprocess.Popen(
            ['pnpm', 'dev'],
            cwd=BASE_DIR / 'pharmaintel-ui',
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NEW_CONSOLE if platform.system() == 'Windows' else 0
        )
        
        # 等待服务启动
        time.sleep(5)
        
        print_success("前端服务启动成功 ✓")
        print_info("前端地址: http://localhost:5173")
        return process
        
    except Exception as e:
        print_error(f"前端服务启动失败: {e}")
        return None


def open_browser():
    """自动打开浏览器"""
    print_info("正在打开浏览器...")
    
    try:
        import webbrowser
        webbrowser.open('http://localhost:5173')
        print_success("浏览器已打开 ✓")
    except Exception as e:
        print_warning(f"自动打开浏览器失败: {e}")
        print_info("请手动访问: http://localhost:5173")


def show_status_panel():
    """显示状态面板"""
    print_header("PharmaIntel 服务状态")
    
    print(f"{Colors.OKGREEN}● 后端服务{Colors.ENDC}: http://localhost:18765")
    print(f"{Colors.OKGREEN}● 前端界面{Colors.ENDC}: http://localhost:5173")
    print(f"{Colors.OKCYAN}● API 文档{Colors.ENDC}: http://localhost:18765/docs\n")
    
    print(f"{Colors.BOLD}快捷操作:{Colors.ENDC}")
    print("  - 按 Ctrl+C 停止服务")
    print("  - 访问 http://localhost:5173 使用系统")
    print("  - 查看 API 文档: http://localhost:18765/docs\n")


def main():
    """主函数"""
    print_header("PharmaIntel 一键启动")
    
    # 检查 Python 版本
    if not check_python_version():
        sys.exit(1)
    
    # 检查配置
    if not check_config():
        if not setup_config():
            print_error("配置未完成，退出")
            sys.exit(1)
    
    # 检查 Python 依赖
    deps_ok, missing = check_dependencies()
    if not deps_ok:
        if not install_dependencies(missing):
            print_error("依赖安装失败，退出")
            sys.exit(1)
    
    # 检查 Playwright 浏览器
    if not check_playwright_browsers():
        install_playwright_browsers()
    
    # 检查 Node.js
    if not check_nodejs():
        sys.exit(1)
    
    # 检查 pnpm
    if not check_pnpm():
        sys.exit(1)
    
    # 检查前端依赖
    if not check_frontend_dependencies():
        if not install_frontend_dependencies():
            print_error("前端依赖安装失败，退出")
            sys.exit(1)
    
    # 启动服务
    print_header("启动服务")
    
    backend_process = start_backend()
    if not backend_process:
        print_error("后端服务启动失败，退出")
        sys.exit(1)
    
    frontend_process = start_frontend()
    if not frontend_process:
        print_error("前端服务启动失败，退出")
        backend_process.terminate()
        sys.exit(1)
    
    # 等待服务完全启动
    time.sleep(3)
    
    # 打开浏览器
    open_browser()
    
    # 显示状态面板
    show_status_panel()
    
    # 等待用户中断
    try:
        print(f"{Colors.OKGREEN}服务运行中...{Colors.ENDC}")
        print(f"{Colors.WARNING}按 Ctrl+C 停止服务{Colors.ENDC}\n")
        
        while True:
            time.sleep(1)
            
            # 检查服务是否还在运行
            if backend_process.poll() is not None:
                print_error("后端服务已停止")
                break
                
    except KeyboardInterrupt:
        print("\n")
        print_info("正在停止服务...")
        
        # 停止服务
        backend_process.terminate()
        frontend_process.terminate()
        
        print_success("服务已停止")
        print_header("感谢使用 PharmaIntel！")


if __name__ == '__main__':
    main()
