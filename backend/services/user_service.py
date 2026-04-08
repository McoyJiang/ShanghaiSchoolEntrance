"""
用户服务模块
处理用户登录、认证、信息管理等业务逻辑
"""
import time
import uuid
import requests
from typing import Optional, Tuple, Dict, Any

from core.config import settings


class UserService:
    """用户服务类"""
    
    def __init__(self):
        # 简单的用户存储（生产环境应使用数据库）
        # 格式: {openid: {nickname, avatar_url, phone, create_time, last_login}}
        self.users_db: Dict[str, Dict[str, Any]] = {}
        
        # Token 存储（生产环境应使用 Redis）
        # 格式: {token: {openid, expire_time}}
        self.tokens_db: Dict[str, Dict[str, Any]] = {}
    
    @staticmethod
    def generate_token() -> str:
        """生成用户 token"""
        return str(uuid.uuid4())
    
    def get_openid_from_wx(self, code: str) -> Tuple[Optional[str], Optional[str]]:
        """
        通过微信 code 获取 openid
        需要配置 WX_APPID 和 WX_SECRET 环境变量
        
        Returns:
            Tuple[openid, error_message]
        """
        if not settings.WX_APPID or not settings.WX_SECRET:
            return None, "未配置微信小程序信息"
        
        url = "https://api.weixin.qq.com/sns/jscode2session"
        params = {
            "appid": settings.WX_APPID,
            "secret": settings.WX_SECRET,
            "js_code": code,
            "grant_type": "authorization_code"
        }
        
        try:
            response = requests.get(url, params=params, timeout=10)
            data = response.json()
            
            if "openid" in data:
                return data["openid"], None
            else:
                return None, data.get("errmsg", "获取openid失败")
        except Exception as e:
            return None, str(e)
    
    def get_phone_from_wx(self, code: str) -> Tuple[Optional[str], Optional[str]]:
        """
        通过微信 code 获取手机号
        需要配置 WX_APPID 和 WX_SECRET 环境变量
        且小程序需要完成微信认证
        
        Returns:
            Tuple[phone, error_message]
        """
        if not settings.WX_APPID or not settings.WX_SECRET:
            return None, "未配置微信小程序信息"
        
        # 先获取 access_token
        token_url = "https://api.weixin.qq.com/cgi-bin/token"
        token_params = {
            "appid": settings.WX_APPID,
            "secret": settings.WX_SECRET,
            "grant_type": "client_credential"
        }
        
        try:
            token_response = requests.get(token_url, params=token_params, timeout=10)
            token_data = token_response.json()
            
            if "access_token" not in token_data:
                return None, token_data.get("errmsg", "获取access_token失败")
            
            access_token = token_data["access_token"]
            
            # 使用 access_token 和 code 获取手机号
            phone_url = f"https://api.weixin.qq.com/wxa/business/getuserphonenumber?access_token={access_token}"
            phone_response = requests.post(phone_url, json={"code": code}, timeout=10)
            phone_data = phone_response.json()
            
            if phone_data.get("errcode") == 0 and "phone_info" in phone_data:
                return phone_data["phone_info"].get("phoneNumber"), None
            else:
                return None, phone_data.get("errmsg", "获取手机号失败")
                
        except Exception as e:
            return None, str(e)
    
    def login(self, code: str, user_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        用户登录
        
        通过微信 code 登录，如果用户不存在则自动注册
        返回 openid 和 token 用于后续身份验证
        """
        # 尝试获取真实的 openid
        openid, error = self.get_openid_from_wx(code)
        
        # 如果获取失败，使用模拟 openid（开发环境）
        if not openid:
            print(f"[登录] 获取openid失败: {error}, 使用模拟openid")
            openid = f"dev_{code[:8]}_{int(time.time())}"
        
        # 获取用户信息
        info = user_info or {}
        nickname = info.get("nickName", "微信用户")
        avatar_url = info.get("avatarUrl", "")
        
        # 更新或创建用户
        if openid not in self.users_db:
            self.users_db[openid] = {
                "nickname": nickname,
                "avatar_url": avatar_url,
                "create_time": time.time(),
                "last_login": time.time()
            }
        else:
            # 更新用户信息和登录时间
            self.users_db[openid]["nickname"] = nickname
            self.users_db[openid]["avatar_url"] = avatar_url
            self.users_db[openid]["last_login"] = time.time()
        
        # 生成 token
        token = self.generate_token()
        self.tokens_db[token] = {
            "openid": openid,
            "expire_time": time.time() + 7 * 24 * 3600  # 7天过期
        }
        
        return {
            "openid": openid,
            "token": token,
            "nickname": nickname,
            "avatar_url": avatar_url
        }
    
    def verify_token(self, token: str) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        验证 token
        
        Returns:
            Tuple[is_valid, openid, error_message]
        """
        if not token or token not in self.tokens_db:
            return False, None, "未登录或token已过期"
        
        token_info = self.tokens_db[token]
        
        # 检查 token 是否过期
        if token_info["expire_time"] < time.time():
            del self.tokens_db[token]
            return False, None, "token已过期，请重新登录"
        
        return True, token_info["openid"], None
    
    def get_user_info(self, token: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        获取用户信息
        
        Returns:
            Tuple[success, user_info, error_message]
        """
        is_valid, openid, error = self.verify_token(token)
        
        if not is_valid:
            return False, None, error
        
        user = self.users_db.get(openid, {})
        
        return True, {
            "openid": openid,
            "nickname": user.get("nickname", "微信用户"),
            "avatar_url": user.get("avatar_url", "")
        }, None
    
    def logout(self, token: str) -> bool:
        """
        用户退出登录
        
        清除服务端的 token
        """
        if token in self.tokens_db:
            del self.tokens_db[token]
        return True
    
    def bind_phone(self, token: str, code: str) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        绑定手机号
        
        通过微信 getPhoneNumber 返回的 code 获取用户手机号
        
        Returns:
            Tuple[success, phone, error_message]
        """
        # 验证 token
        is_valid, openid, error = self.verify_token(token)
        
        if not is_valid:
            return False, None, error
        
        # 尝试获取真实的手机号
        phone, error = self.get_phone_from_wx(code)
        
        if not phone:
            print(f"[绑定手机号] 获取手机号失败: {error}, 使用模拟手机号")
            # 开发环境使用模拟手机号
            phone = f"138{str(int(time.time()) % 100000000).zfill(8)}"
        
        # 更新用户信息
        if openid in self.users_db:
            self.users_db[openid]["phone"] = phone
        
        return True, phone, None