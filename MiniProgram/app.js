// app.js
const Towxml = require('/towxml/index')

App({
  onLaunch() {
    // 初始化云开发环境
    // 注意：请将 env 替换为您的云开发环境ID
    if (wx.cloud) {
      wx.cloud.init({
        env: 'prod-XXX',
        traceUser: true
      })
      console.log('云开发初始化成功')
    } else {
      console.warn('请使用 2.2.3 或以上的基础库以使用云能力')
    }

    // 初始化 towxml
    this.towxml = new Towxml()

    // 展示本地存储能力
    const logs = wx.getStorageSync('logs') || []
    logs.unshift(Date.now())
    wx.setStorageSync('logs', logs)

    // 登录
    wx.login({
      success: res => {
        // 发送 res.code 到后台换取 openId, sessionKey, unionId
      }
    })
  },

  globalData: {
    userInfo: null,
    // 全局towxml实例
    towxml: null
  }
})
