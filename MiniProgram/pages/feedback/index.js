// pages/feedback/index.js
const { request } = require('../../utils/request')

Page({
  /**
   * 页面的初始数据
   */
  data: {
    selectedType: 'bug',  // 默认选择Bug反馈
    content: '',          // 反馈内容
    contact: '',          // 联系方式
    submitting: false     // 是否正在提交
  },

  /**
   * 生命周期函数--监听页面加载
   */
  onLoad(options) {
    // 获取用户信息
    const userInfo = wx.getStorageSync('userInfo')
    if (userInfo && userInfo.openid) {
      this.setData({
        userId: userInfo.openid
      })
    }
  },

  /**
   * 选择反馈类型
   */
  selectType(e) {
    const type = e.currentTarget.dataset.type
    this.setData({
      selectedType: type
    })
  },

  /**
   * 输入反馈内容
   */
  onContentInput(e) {
    this.setData({
      content: e.detail.value
    })
  },

  /**
   * 输入联系方式
   */
  onContactInput(e) {
    this.setData({
      contact: e.detail.value
    })
  },

  /**
   * 提交反馈
   */
  submitFeedback() {
    const that = this
    
    // 验证内容
    if (!that.data.content.trim()) {
      wx.showToast({
        title: '请输入反馈内容',
        icon: 'none'
      })
      return
    }

    // 获取用户ID
    let userId = that.data.userId
    if (!userId) {
      const userInfo = wx.getStorageSync('userInfo')
      if (userInfo && userInfo.openid) {
        userId = userInfo.openid
      } else {
        // 如果没有用户ID，使用游客ID
        userId = 'guest_' + Date.now()
      }
    }

    that.setData({ submitting: true })

    // 调用后端接口
    request({
      url: '/api/feedback/submit',
      method: 'POST',
      data: {
        user_id: userId,
        type: that.data.selectedType,
        content: that.data.content.trim(),
        contact: that.data.contact.trim() || null,
        images: []
      }
    }).then(res => {
      that.setData({ submitting: false })
      
      if (res && res.code === 0) {
        wx.showToast({
          title: '提交成功',
          icon: 'success'
        })
        
        // 清空表单
        that.setData({
          content: '',
          contact: ''
        })
        
        // 延迟返回上一页
        setTimeout(() => {
          wx.navigateBack()
        }, 1500)
      } else {
        wx.showToast({
          title: res.message || '提交失败',
          icon: 'none'
        })
      }
    }).catch(err => {
      that.setData({ submitting: false })
      console.error('提交反馈失败：', err)
      wx.showToast({
        title: '提交失败，请重试',
        icon: 'none'
      })
    })
  },

  /**
   * 生命周期函数--监听页面初次渲染完成
   */
  onReady() {

  },

  /**
   * 生命周期函数--监听页面显示
   */
  onShow() {

  },

  /**
   * 生命周期函数--监听页面隐藏
   */
  onHide() {

  },

  /**
   * 生命周期函数--监听页面卸载
   */
  onUnload() {

  },

  /**
   * 页面相关事件处理函数--监听用户下拉动作
   */
  onPullDownRefresh() {

  },

  /**
   * 页面上拉触底事件的处理函数
   */
  onReachBottom() {

  },

  /**
   * 用户点击右上角分享
   */
  onShareAppMessage() {

  }
})