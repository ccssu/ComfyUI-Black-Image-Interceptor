import torch
import platform
import subprocess
import sys
import os
import shutil

class HaltAndLogOnBlackImage:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "image": ("IMAGE",),
                # 判定黑图的阈值，默认 0.01
                "threshold": ("FLOAT", {"default": 0.01, "min": 0.0, "max": 1.0, "step": 0.001}),
            }
        }
    
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "check_image"
    CATEGORY = "image/filters"

    def get_ram_info(self):
        """免依赖获取系统内存 (优先尝试 psutil，其次读 Linux 原生文件)"""
        try:
            import psutil
            mem = psutil.virtual_memory()
            return f"总计: {mem.total / (1024**3):.2f} GB | 已用: {mem.used / (1024**3):.2f} GB | 可用: {mem.available / (1024**3):.2f} GB"
        except ImportError:
            if platform.system() == "Linux":
                try:
                    meminfo = {}
                    with open('/proc/meminfo', 'r') as f:
                        for line in f:
                            parts = line.split(':')
                            if len(parts) == 2:
                                meminfo[parts[0].strip()] = int(parts[1].strip().split()[0])
                    total = meminfo.get('MemTotal', 0) / (1024**2)
                    free = meminfo.get('MemAvailable', meminfo.get('MemFree', 0)) / (1024**2)
                    used = total - free
                    return f"总计: {total:.2f} GB | 已用: {used:.2f} GB | 可用: {free:.2f} GB"
                except Exception:
                    pass
        return "无法获取内存信息 (需 Linux 环境或安装 psutil)"

    def get_disk_info(self):
        """获取容器系统盘空间"""
        try:
            total, used, free = shutil.disk_usage("/")
            return f"总计: {total / (1024**3):.2f} GB | 已用: {used / (1024**3):.2f} GB | 可用: {free / (1024**3):.2f} GB"
        except Exception:
            return "无法获取磁盘信息"

    def get_vram_info(self):
        """获取当前 PyTorch 占用的显存状态"""
        if torch.cuda.is_available():
            allocated = torch.cuda.memory_allocated(0) / (1024**3)
            reserved = torch.cuda.memory_reserved(0) / (1024**3)
            return f"已分配(Allocated): {allocated:.2f} GB | 缓存池(Reserved): {reserved:.2f} GB"
        return "未检测到 CUDA 显存信息"

    def get_detailed_env_info(self):
        """抓取并排版所有系统、资源、硬件与环境变量"""
        info = []
        info.append("=========================================")
        info.append("        【系统资源与环境详细快照】        ")
        info.append("=========================================")
        
        # 1. 基础系统与资源
        info.append(f"[操作系统]: {platform.system()} {platform.release()} ({platform.machine()})")
        info.append(f"[环境版本]: Python {sys.version.split(' ')[0]} | PyTorch {torch.__version__}")
        info.append(f"[系统内存]: {self.get_ram_info()}")
        info.append(f"[容器磁盘]: {self.get_disk_info()}")
        info.append("-" * 40)
        
        # 2. 显卡与显存信息
        try:
            nvidia_smi = subprocess.check_output(
                ["nvidia-smi", "-L"], 
                stderr=subprocess.STDOUT, 
                text=True
            ).strip()
            info.append(f"[显卡硬件]:\n{nvidia_smi}")
        except Exception:
            if torch.cuda.is_available():
                info.append(f"[显卡硬件]: {torch.cuda.get_device_name(0)} (未找到 nvidia-smi)")
            else:
                info.append("[显卡硬件]: 未检测到 NVIDIA 显卡")
                
        info.append(f"[瞬时显存]: {self.get_vram_info()}")
        info.append("-" * 40)
        
        # 3. 环境变量
        info.append("[环境变量 (ENV)]:")
        sorted_envs = sorted(os.environ.items())
        for key, value in sorted_envs:
            info.append(f"  {key}={value}")
            
        info.append("=========================================")
        return "\n".join(info)

    def check_image(self, image, threshold):
        brightness = torch.mean(image).item()
        
        # 判定为黑图
        if brightness <= threshold:
            env_details = self.get_detailed_env_info()
            
            error_msg = (
                f"\n🚨🚨 触发黑图拦截机制 🚨🚨\n"
                f"【拦截详情】\n"
                f"当前图片亮度 : {brightness:.5f} \n"
                f"设定的阈值   : {threshold}\n"
                f"工作流状态   : 当前任务已强制中断！队列中的后续任务将自动继续执行。\n\n"
                f"{env_details}\n"
            )
            
            # 1. 完整打印到后台，方便通过 docker logs 审查
            print(error_msg)
            
            # 2. 抛出异常中断当前图片，并将内容显示在前端 UI 上
            raise ValueError(error_msg)
        
        # 正常图片放行
        return (image,)

# 注册节点
NODE_CLASS_MAPPINGS = {
    "HaltAndLogOnBlackImage": HaltAndLogOnBlackImage
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "HaltAndLogOnBlackImage": "Halt & Log Black Image 🛑"
}


if __name__ == '__main__':
    env_details = HaltAndLogOnBlackImage().get_detailed_env_info()
    print(env_details)

