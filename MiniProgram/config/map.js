/**
 * 地图配置文件
 * 腾讯地图Key配置
 * 
 * 申请步骤：
 * 1. 访问 https://lbs.qq.com/ 注册账号
 * 2. 创建应用，选择"WebService API"
 * 3. 将获取的Key填入下方 TENCENT_MAP_KEY
 * 4. 在微信小程序后台配置服务器域名：https://apis.map.qq.com
 */

const MAP_CONFIG = {
  // 腾讯地图Key（请替换为您自己的Key）
  TENCENT_MAP_KEY: 'XXX',
  
  // 地理编码API地址
  GEOCODER_URL: 'https://apis.map.qq.com/ws/geocoder/v1/'
}

module.exports = MAP_CONFIG