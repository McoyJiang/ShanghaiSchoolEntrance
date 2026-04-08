/**
 * API 配置文件
 * 
 * 使用说明：
 * 1. 开发环境（开发工具）：使用 dev 配置，可以在本地开发工具中勾选"不校验合法域名"
 * 2. 生产环境：使用 prod 配置，使用 wx.cloud.callContainer 云托管调用
 * 
 * 云托管调用优势：
 * - 无需配置域名白名单
 * - 自动鉴权
 * - 可用于正式发布
 * 
 * 切换环境：修改 currentEnv 的值
 */

const env = {
  dev: {
    apiBaseUrl: 'http://localhost:8000',
    description: '开发环境'
  },
  prod: {
    apiBaseUrl: 'https://your-domain.com',
    description: '生产环境'
  }
}

const currentEnv = 'dev'  // 开发时使用 dev

/**
 * 获取当前环境的配置
 */
function getConfig() {
  return env[currentEnv]
}

/**
 * 获取API基础URL（仅用于开发环境）
 */
function getApiBaseUrl() {
  return env[currentEnv].apiBaseUrl
}

/**
 * 判断是否为开发环境
 */
function isDev() {
  return currentEnv === 'dev'
}

/**
 * 是否使用云托管调用
 */
function useCloudCall() {
  return env[currentEnv].useCloudCall === true
}

/**
 * 获取云托管配置
 */
function getCloudConfig() {
  return {
    envId: env[currentEnv].envId,
    serviceName: env[currentEnv].serviceName
  }
}

/**
 * 构建完整的API URL（仅用于开发环境）
 * @param {string} path - API路径，如 '/api/schools'
 * @returns {string} 完整的URL
 */
function buildApiUrl(path) {
  const baseUrl = getApiBaseUrl()
  // 确保path以/开头
  if (!path.startsWith('/')) {
    path = '/' + path
  }
  return baseUrl + path
}

module.exports = {
  env,
  currentEnv,
  getConfig,
  getApiBaseUrl,
  isDev,
  useCloudCall,
  getCloudConfig,
  buildApiUrl
}