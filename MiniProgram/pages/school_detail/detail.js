// pages/school/detail.js
const { request } = require('../../utils/request')
const MAP_CONFIG = require('../../config/map')

Page({

  /**
   * Page initial data
   */
  data: {
    school: null,
    loading: true,
    schoolId: '',
    avgClassSize: 0,
    showBasicInfo: true,
    showIntro: true,
    isFavorite: false
  },

  /**
   * Lifecycle function--Called when page load
   */
  onLoad(options) {
    const { schoolId } = options
    if (schoolId) {
      this.setData({ schoolId })
      this.loadSchoolDetail(schoolId)
    } else {
      wx.showToast({
        title: '学校ID不存在',
        icon: 'error'
      })
      setTimeout(() => {
        wx.navigateBack()
      }, 1500)
    }
  },

  /**
   * 加载学校详情
   */
  loadSchoolDetail(schoolId) {
    this.setData({ loading: true })

    request({
      url: `/api/schools/${schoolId}`,
      method: 'GET'
    }).then(res => {
      if (res.code === 200 && res.data) {
        const schoolData = res.data
        let avgClassSize = 0
        
        // 计算平均班额
        if (schoolData.school_scale) {
          avgClassSize = Math.floor(schoolData.school_scale.students / schoolData.school_scale.classes)
        }
        
        this.setData({
          school: schoolData,
          avgClassSize: avgClassSize,
          loading: false
        })
        
        // 设置页面标题
        wx.setNavigationBarTitle({
          title: schoolData.school_name
        })
      } else {
        wx.showToast({
          title: res.message || '加载失败',
          icon: 'error'
        })
        this.setData({ loading: false })
      }
    }).catch(err => {
      console.error('加载学校详情失败:', err)
      wx.showToast({
        title: '网络错误',
        icon: 'error'
      })
      this.setData({ loading: false })
    })
  },

  /**
   * 计算平均班额
   */
  calculateAvgClassSize() {
    const { school } = this.data
    if (school && school.school_scale) {
      const avg = Math.floor(school.school_scale.students / school.school_scale.classes)
      this.setData({
        avgClassSize: avg
      })
    }
  },

  /**
   * 跳转到AI搜索
   */
  goToAI() {
    const { school } = this.data
    if (school) {
      wx.switchTab({
        url: '/pages/ai/index',
        success: () => {
          // 可以通过全局事件或存储传递学校名称
          wx.setStorageSync('selected_school', school.school_name)
        }
      })
    }
  },

  /**
   * 返回上一页
   */
  goBack() {
    wx.navigateBack()
  },

  /**
   * 切换基本信息展开/收起
   */
  toggleBasicInfo() {
    this.setData({
      showBasicInfo: !this.data.showBasicInfo
    })
  },

  /**
   * 切换学校简介展开/收起
   */
  toggleIntro() {
    this.setData({
      showIntro: !this.data.showIntro
    })
  },

  /**
   * 拨打电话
   */
  onCall() {
    const { school } = this.data
    if (school && school.basic_info && school.basic_info.phone) {
      wx.makePhoneCall({
        phoneNumber: school.basic_info.phone,
        fail: (err) => {
          if (err.errMsg !== 'makePhoneCall:fail cancel') {
            wx.showToast({
              title: '拨号失败',
              icon: 'none'
            })
          }
        }
      })
    }
  },

  /**
   * 导航到学校
   */
  onNavigate() {
    const { school } = this.data
    if (!school || !school.basic_info || !school.basic_info.address) {
      wx.showToast({
        title: '暂无地址信息',
        icon: 'none'
      })
      return
    }

    // 检查是否配置了地图Key
    if (!MAP_CONFIG.TENCENT_MAP_KEY || MAP_CONFIG.TENCENT_MAP_KEY === 'YOUR_TENCENT_MAP_KEY') {
      // 未配置Key，使用备选方案
      this._showNavigationFallback(school)
      return
    }

    wx.showLoading({ title: '获取位置中...' })
    
    // 使用腾讯地图地理编码API获取经纬度
    wx.request({
      url: MAP_CONFIG.GEOCODER_URL,
      data: {
        address: school.basic_info.address,
        key: MAP_CONFIG.TENCENT_MAP_KEY
      },
      success: (res) => {
        wx.hideLoading()
        if (res.data.status === 0 && res.data.result && res.data.result.location) {
          const location = res.data.result.location
          // 打开微信内置地图，用户可选择第三方地图APP导航
          wx.openLocation({
            latitude: location.lat,
            longitude: location.lng,
            name: school.school_name,
            address: school.basic_info.address,
            scale: 18,
            fail: (err) => {
              console.error('打开地图失败:', err)
              this._showNavigationFallback(school)
            }
          })
        } else {
          console.warn('地理编码失败:', res.data)
          this._showNavigationFallback(school)
        }
      },
      fail: (err) => {
        wx.hideLoading()
        console.error('请求地理编码失败:', err)
        this._showNavigationFallback(school)
      }
    })
  },

  /**
   * 导航备选方案（复制地址或显示操作菜单）
   */
  _showNavigationFallback(school) {
    wx.showModal({
      title: '导航提示',
      content: '无法获取精确位置，是否复制地址到剪贴板？',
      confirmText: '复制地址',
      cancelText: '取消',
      success: (res) => {
        if (res.confirm) {
          wx.setClipboardData({
            data: school.basic_info.address,
            success: () => {
              wx.showToast({
                title: '地址已复制',
                icon: 'success'
              })
            }
          })
        }
      }
    })
  },

  /**
   * 收藏/取消收藏
   */
  onFavorite() {
    const { isFavorite, school } = this.data
    const newState = !isFavorite
    
    this.setData({ isFavorite: newState })
    
    // 保存到本地存储
    const favorites = wx.getStorageSync('favorite_schools') || []
    if (newState) {
      // 添加收藏
      if (!favorites.includes(school.school_id)) {
        favorites.push(school.school_id)
      }
      wx.showToast({
        title: '收藏成功',
        icon: 'success'
      })
    } else {
      // 取消收藏
      const index = favorites.indexOf(school.school_id)
      if (index > -1) {
        favorites.splice(index, 1)
      }
      wx.showToast({
        title: '已取消收藏',
        icon: 'none'
      })
    }
    wx.setStorageSync('favorite_schools', favorites)
  },

  /**
   * 检查是否已收藏
   */
  checkFavorite() {
    const { school } = this.data
    if (school) {
      const favorites = wx.getStorageSync('favorite_schools') || []
      this.setData({
        isFavorite: favorites.includes(school.school_id)
      })
    }
  },

  /**
   * Lifecycle function--Called when page is initially rendered
   */
  onReady() {

  },

  /**
   * Lifecycle function--Called when page show
   */
  onShow() {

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
    this.loadSchoolDetail(this.data.schoolId)
    wx.stopPullDownRefresh()
  },

  /**
   * Called when page reach bottom
   */
  onReachBottom() {

  },

  /**
   * 点击分享按钮
   */
  onShare() {
    // 触发分享菜单
    // 注意：小程序要求分享必须通过button组件触发，这里已经通过bindtap绑定
  },

  /**
   * Called when user click on the top right corner to share
   */
  onShareAppMessage() {
    const { school } = this.data
    if (school) {
      return {
        title: `【${school.basic_info.school_type || '学校'}】${school.school_name} - ${school.district || ''}${school.town || ''}`,
        path: `/pages/school_detail/detail?schoolId=${school.school_id}`,
        imageUrl: '' // 可以设置自定义分享图片
      }
    }
  },

  /**
   * 分享到朋友圈
   */
  onShareTimeline() {
    const { school } = this.data
    if (school) {
      return {
        title: `【${school.basic_info.school_type || '学校'}】${school.school_name}`,
        query: `schoolId=${school.school_id}`,
        imageUrl: '' // 可以设置自定义分享图片
      }
    }
  }
})