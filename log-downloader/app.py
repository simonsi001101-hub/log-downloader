from flask import Flask, render_template, request, send_file
import paramiko
import os
from datetime import datetime
import tempfile
import logging

app = Flask(__name__)

# 配置日志
logging.basicConfig(level=logging.INFO)

# 从环境变量读取 SSH 配置
SSH_CONFIG = {
    'hostname': os.getenv('SSH_HOST', '192.168.10.24'),
    'username': os.getenv('SSH_USER', 'root'),
    'password': os.getenv('SSH_PASSWORD', 'Mowr@t0r5678'),
    'port': int(os.getenv('SSH_PORT', '22'))
}

# 选项映射
OPTION_MAPPING = {
    '1': {'name': '定位', 'folders': ['/userdata/logs/vins_estimator', '/userdata/logs/loop_fusion', '/userdata/maps']},
    '2': {'name': '导航', 'folders': ['/userdata/logs/planner', '/userdata/maps', '/userdata/logs/record']},
    '3': {'name': '感知', 'folders': ['/userdata/logs/dense_stereo']},
    '4': {'name': '传感器', 'folders': ['/userdata/logs/pub_node']},
    '5': {'name': 'system_server', 'folders': ['/userdata/logs/system_server']},
    '6': {'name': 'SPC', 'folders': ['/userdata/logs/spc']},
    '7': {'name': '感知误检图片', 'folders': ['/userdata/logs/dump1']},
    '9': {'name': 'netlink_managent', 'folders': ['/userdata/logs/netlink_managent']}
}

def create_ssh_client():
    """创建 SSH 客户端"""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(**SSH_CONFIG)
    return client

def compress_and_download(option, custom_path=None):
    """压缩并下载文件"""
    client = None
    sftp = None
    
    try:
        client = create_ssh_client()
        sftp = client.open_sftp()
        
        current_datetime = datetime.now().strftime("%m%d%H%M")
        
        if option == '8' and custom_path:
            # 自定义路径
            stdin, stdout, stderr = client.exec_command(f'[ -d "{custom_path}" ] && echo "directory" || ([ -f "{custom_path}" ] && echo "file" || echo "none")')
            path_type = stdout.read().decode().strip()
            
            if path_type == 'directory':
                folders = [custom_path]
                tar_name = f"{os.path.basename(custom_path)}_{current_datetime}.tar.gz"
            elif path_type == 'file':
                # 直接下载文件
                local_temp = tempfile.NamedTemporaryFile(delete=False, suffix=f"_{os.path.basename(custom_path)}")
                local_path = local_temp.name
                local_temp.close()
                
                sftp.get(custom_path, local_path)
                return local_path, os.path.basename(custom_path)
            else:
                raise Exception("无效路径")
        else:
            # 预定义选项
            config = OPTION_MAPPING.get(option)
            if not config:
                raise Exception("无效选项")
            
            folders = config['folders']
            tar_name = f"{config['name']}_logs_{current_datetime}.tar.gz"
        
        # 创建压缩包
        folder_str = " ".join(folders)
        compress_cmd = f"tar -czf /tmp/{tar_name} {folder_str}"
        stdin, stdout, stderr = client.exec_command(compress_cmd)
        
        error_output = stderr.read().decode()
        if error_output and 'Removing leading' not in error_output:
            raise Exception(f"压缩文件时出错: {error_output}")
        
        # 下载到临时文件
        local_temp = tempfile.NamedTemporaryFile(delete=False, suffix=f"_{tar_name}")
        local_path = local_temp.name
        local_temp.close()
        
        sftp.get(f"/tmp/{tar_name}", local_path)
        
        # 删除远程压缩包
        client.exec_command(f"rm /tmp/{tar_name}")
        
        return local_path, tar_name
        
    except Exception as e:
        raise e
    finally:
        if sftp:
            sftp.close()
        if client:
            client.close()

@app.route('/')
def index():
    return render_template('index.html', options=OPTION_MAPPING)

@app.route('/download', methods=['POST'])
def download_logs():
    try:
        option = request.form.get('option')
        custom_path = request.form.get('custom_path', '').strip()
        
        if not option:
            return "请选择操作选项", 400
        
        local_path, filename = compress_and_download(option, custom_path)
        
        return send_file(
            local_path,
            as_attachment=True,
            download_name=filename,
            mimetype='application/gzip' if filename.endswith('.gz') else 'application/octet-stream'
        )
        
    except Exception as e:
        return f"错误: {str(e)}", 500

# Vercel 需要这个
if __name__ == '__main__':
    app.run(debug=True)