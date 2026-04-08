// pages/mine/index.js
const { request } = require('../../utils/request')

Page({
  /**
   * Page initial data
   */
  data: {
    userInfo: null,
    isLoggedIn: false,
    tempAvatarUrl: '',  // 临时头像
    tempNickname: '',   // 临时昵称
    showLogin: true    // 显示登录面板
  },

  /**
   * Lifecycle function--Called when page load
   */
  onLoad(options) {
    this.checkLoginStatus()
  },

  /**
   * Lifecycle function--Called when page show
   */
  onShow() {
    this.checkLoginStatus()
  },

  /**
   * 检查登录状态
   */
  checkLoginStatus() {
    const userInfo = wx.getStorageSync('userInfo')
    if (userInfo) {
      this.setData({
        userInfo: userInfo,
        isLoggedIn: true,
        tempAvatarUrl: userInfo.avatarUrl || '',
        tempNickname: userInfo.nickName || ''
      })
    }
  },

  /**
   * 选择头像回调
   */
  onChooseAvatar(e) {
    const { avatarUrl } = e.detail
    console.log('选择的头像：', avatarUrl)
    this.setData({
      tempAvatarUrl: avatarUrl
    })
  },

  /**
   * 昵称输入回调
   */
  onNicknameInput(e) {
    this.setData({
      tempNickname: e.detail.value
    })
  },

  /**
   * 昵称输入框失去焦点
   */
  onNicknameBlur(e) {
    console.log('昵称：', e.detail.value)
  },

  /**
   * 处理登录
   */
  handleLogin() {
    const that = this
    
    // 检查是否选择了头像和昵称
    if (!that.data.tempNickname) {
      wx.showToast({
        title: '请输入昵称',
        icon: 'none'
      })
      return
    }
    
    wx.showLoading({
      title: '登录中...',
    })

    // 使用 Promise 包装 wx.login，并添加超时处理
    that.wxLoginWithTimeout(5000)
      .then((code) => {
        console.log('wx.login success, code:', code)
        that.loginToServer(code)
      })
      .catch((err) => {
        wx.hideLoading()
        console.error('wx.login 失败或超时：', err)
        // 登录失败，使用本地模拟登录
        that.handleLoginSuccess()
      })
  },

  /**
   * wx.login 带 Promise 和超时处理
   * @param {number} timeout - 超时时间（毫秒）
   */
  wxLoginWithTimeout(timeout) {
    return new Promise((resolve, reject) => {
      let resolved = false
      
      // 设置超时
      const timer = setTimeout(() => {
        if (!resolved) {
          resolved = true
          reject(new Error('wx.login timeout'))
        }
      }, timeout)
      
      // 调用 wx.login
      wx.login({
        success: (res) => {
          if (!resolved) {
            resolved = true
            clearTimeout(timer)
            if (res.code) {
              resolve(res.code)
            } else {
              reject(new Error('wx.login 返回的 code 为空'))
            }
          }
        },
        fail: (err) => {
          if (!resolved) {
            resolved = true
            clearTimeout(timer)
            reject(err)
          }
        },
        complete: () => {
          // 确保清理定时器
          clearTimeout(timer)
        }
      })
    })
  },

  /**
   * 登录到服务器
   * @param {string} code - 微信登录凭证
   */
  loginToServer(code) {
    const that = this

    // 调用后端接口进行登录
    request({
      url: '/api/user/login',
      method: 'POST',
      data: {
        code: code,
        userInfo: {
          nickName: that.data.tempNickname,
          avatarUrl: that.data.tempAvatarUrl
        }
      }
    }).then(res => {
      wx.hideLoading()
      console.log('登录接口返回：', res)
      
      if (res && res.code === 0) {
        // 登录成功，保存用户信息
        const userData = res.data
        const fullUserInfo = {
          nickName: that.data.tempNickname || userData.nickname || '微信用户',
          avatarUrl: that.data.tempAvatarUrl || userData.avatar_url || '',
          openid: userData.openid || '',
          token: userData.token || ''
        }
        
        // 保存到本地存储
        wx.setStorageSync('userInfo', fullUserInfo)
        wx.setStorageSync('token', userData.token || '')
        
        that.setData({
          userInfo: fullUserInfo,
          isLoggedIn: true
        })
        
        wx.showToast({
          title: '登录成功',
          icon: 'success'
        })
      } else {
        // 后端返回错误，仍然保存用户信息
        console.log('后端登录失败：', res)
        that.handleLoginSuccess()
      }
    }).catch(err => {
      wx.hideLoading()
      console.error('请求后端登录接口失败：', err)
      that.handleLoginSuccess()
    })
  },

  /**
   * 本地登录成功处理
   */
  handleLoginSuccess() {
    const fullUserInfo = {
      nickName: this.data.tempNickname || '微信用户',
      avatarUrl: this.data.tempAvatarUrl || '',
      openid: 'local_' + Date.now()
    }
    
    wx.setStorageSync('userInfo', fullUserInfo)
    
    this.setData({
      userInfo: fullUserInfo,
      isLoggedIn: true
    })
    
    wx.showToast({
      title: '登录成功',
      icon: 'success'
    })
  },

  /**
   * 获取手机号回调
   */
  onGetPhoneNumber(e) {
    const that = this
    console.log('getPhoneNumber 回调：', e.detail)
    
    if (e.detail.errMsg === 'getPhoneNumber:ok') {
      // 用户同意授权手机号
      const { code } = e.detail
      if (code) {
        wx.showLoading({ title: '绑定中...' })
        
        // 发送到后端解密手机号
        request({
          url: '/api/user/bindPhone',
          method: 'POST',
          data: {
            code: code,
            token: wx.getStorageSync('token')
          }
        }).then(res => {
          wx.hideLoading()
          console.log('绑定手机号返回：', res)
          
          if (res && res.code === 0) {
            const phone = res.data.phone || ''
            
            // 更新用户信息
            const userInfo = that.data.userInfo
            userInfo.phone = phone
            wx.setStorageSync('userInfo', userInfo)
            
            that.setData({ userInfo })
            
            wx.showToast({
              title: '绑定成功',
              icon: 'success'
            })
          } else {
            wx.showToast({
              title: '绑定失败',
              icon: 'none'
            })
          }
        }).catch(err => {
          wx.hideLoading()
          console.error('绑定手机号失败：', err)
          wx.showToast({
            title: '绑定失败',
            icon: 'none'
          })
        })
      }
    } else {
      wx.showToast({
        title: '您拒绝了授权',
        icon: 'none'
      })
    }
  },

  /**
   * 跳过绑定手机号
   */
  skipBindPhone() {
    wx.showToast({
      title: '可以稍后再绑定',
      icon: 'none'
    })
  },

  /**
   * 处理退出登录
   */
  handleLogout() {
    const that = this
    
    wx.showModal({
      title: '提示',
      content: '确定要退出登录吗？',
      success: (res) => {
        if (res.confirm) {
          // 清除本地存储的用户信息
          wx.removeStorageSync('userInfo')
          wx.removeStorageSync('token')
          
          that.setData({
            userInfo: null,
            isLoggedIn: false,
            tempAvatarUrl: '',
            tempNickname: ''
          })
          
          wx.showToast({
            title: '已退出登录',
            icon: 'success'
          })
        }
      }
    })
  },

  /**
   * 处理菜单点击
   */
  handleMenuClick(e) {
    const type = e.currentTarget.dataset.type
    
    switch (type) {
      case 'about':
        wx.showModal({
          title: '关于我们',
          content: '上海入学助手是一款帮助家长了解上海学校信息、入学政策的小程序。',
          showCancel: false
        })
        break
    }
  },

  /**
   * Lifecycle function--Called when page is initially rendered
   */
  onReady() {

  },

  /**
   * Lifecycle function--Called when page hide
   */
  onHide() {

  },

  /**
   * Lifecycle function--Called when page unload
   */
  onUnload() {

  },

  /**
   * Page event handler function--Called when user drop down
   */
  onPullDownRefresh() {

  },

  /**
   * Called when page reach bottom
   */
  onReachBottom() {

  },

  /**
   * Called when user click on the top right corner to share
   */
  onShareAppMessage() {

  }
})