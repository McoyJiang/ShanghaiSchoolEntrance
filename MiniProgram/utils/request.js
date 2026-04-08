/**
 * 统一请求封装
 * 
 * 支持两种请求方式：
 * 1. 开发环境：使用 wx.request HTTP 请求
 * 2. 生产环境：使用 wx.cloud.callContainer 云托管调用
 */

const { useCloudCall, getCloudConfig, buildApiUrl, isDev } = require('../config/api')

/**
 * 统一请求方法
 * @param {Object} options - 请求配置
 * @param {string} options.url - 请求路径，如 '/api/schools'
 * @param {string} options.method - 请求方法，默认 'GET'
 * @param {Object} options.data - 请求数据
 * @param {Object} options.header - 请求头
 * @returns {Promise} 返回 Promise 对象
 */
function request(options) {
  return new Promise((resolve, reject) => {
    // 确保路径以 / 开头
    let path = options.url
    if (!path.startsWith('/')) {
      path = '/' + path
    }

    if (useCloudCall()) {
      // 生产环境：使用云托管调用
      const cloudConfig = getCloudConfig()
      
      wx.cloud.callContainer({
        config: {
          env: cloudConfig.envId
        },
        path: path,
        method: options.method || 'POST',
        data: options.data,
        header: {
          'content-type': 'application/json',
          'X-WX-SERVICE': cloudConfig.serviceName,  // 指定云托管服务名
          ...(options.header || {})
        },
        success: (res) => {
          // 云托管返回的数据结构
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(res.data)
          } else {
            reject({
              errMsg: `请求失败: ${res.statusCode}`,
              statusCode: res.statusCode,
              data: res.data
            })
          }
        },
        fail: (err) => {
          console.error('云托管请求失败:', err)
          reject(err)
        }
      })
    } else {
      // 开发环境：使用 HTTP 请求
      wx.request({
        url: buildApiUrl(path),
        method: options.method || 'GET',
        data: options.data,
        header: options.header || {
          'content-type': 'application/json'
        },
        success: (res) => {
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(res.data)
          } else {
            reject({
              errMsg: `请求失败: ${res.statusCode}`,
              statusCode: res.statusCode,
              data: res.data
            })
          }
        },
        fail: (err) => {
          console.error('HTTP请求失败:', err)
          reject(err)
        }
      })
    }
  })
}

/**
 * 流式请求方法（用于 AI 对话等场景）
 * @param {Object} options - 请求配置
 * @param {string} options.url - 请求路径
 * @param {string} options.method - 请求方法
 * @param {Object} options.data - 请求数据
 * @param {Function} options.onChunk - 数据块回调
 * @param {Function} options.onSuccess - 成功回调
 * @param {Function} options.onFail - 失败回调
 * @returns {Object} 返回请求任务对象
 */
function streamRequest(options) {
  // 确保路径以 / 开头
  let path = options.url
  if (!path.startsWith('/')) {
    path = '/' + path
  }

  if (useCloudCall()) {
    // 云托管流式请求
    const cloudConfig = getCloudConfig()
    
    const requestTask = wx.cloud.callContainer({
      config: {
        env: cloudConfig.envId
      },
      path: path,
      method: options.method || 'POST',
      data: options.data,
      header: {
        'content-type': 'application/json',
        'X-WX-SERVICE': cloudConfig.serviceName,  // 指定云托管服务名
        ...(options.header || {})
      },
      responseType: 'arraybuffer',
      success: (res) => {
        // 云托管不支持真正的流式响应，在成功回调中一次性处理数据
        if (options.onChunk && res.data) {
          options.onChunk(res.data)
        }
        if (options.onSuccess) {
          options.onSuccess(res)
        }
      },
      fail: (err) => {
        console.error('云托管流式请求失败:', err)
        if (options.onFail) {
          options.onFail(err)
        }
      }
    }) || {}  // 确保不为 undefined

    // 安全监听数据块（云托管可能不支持）
    if (requestTask && requestTask.onChunkReceived && options.onChunk) {
      requestTask.onChunkReceived((res) => {
        options.onChunk(res.data)
      })
    }

    return requestTask
  } else {
    // HTTP 流式请求
    const requestTask = wx.request({
      url: buildApiUrl(path),
      method: options.method || 'POST',
      data: options.data,
      header: options.header || {
        'content-type': 'application/json'
      },
      enableChunked: true,
      responseType: 'arraybuffer',
      success: (res) => {
        if (options.onSuccess) {
          options.onSuccess(res)
        }
      },
      fail: (err) => {
        console.error('HTTP流式请求失败:', err)
        if (options.onFail) {
          options.onFail(err)
        }
      }
    })

    // 监听数据块
    if (requestTask.onChunkReceived && options.onChunk) {
      requestTask.onChunkReceived((res) => {
        options.onChunk(res.data)
      })
    }

    return requestTask
  }
}

/**
 * ArrayBuffer 转字符串
 * @param {ArrayBuffer} arrayBuffer - ArrayBuffer 数据
 * @returns {string} 字符串
 */
function arrayBufferToString(arrayBuffer) {
  const uint8Array = new Uint8Array(arrayBuffer)
  let result = ''
  for (let i = 0; i < uint8Array.length; i++) {
    result += String.fromCharCode(uint8Array[i])
  }
  return decodeURIComponent(escape(result))
}

module.exports = {
  request,
  streamRequest,
  arrayBufferToString,
  useCloudCall,
  isDev
}