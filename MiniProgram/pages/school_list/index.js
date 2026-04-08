// pages/school/index.js
const { request } = require('../../utils/request')

Page({

  /**
   * Page initial data
   */
  data: {
    schools: [],
    loading: false,
    filteredSchools: [],
    selectedDistrict: '嘉定区',
    selectedTown: '全部',
    selectedType: '全部',
    selectedPeriod: '全部',
    districts: ['嘉定区'],
    towns: [],
    types: ['全部'],
    periods: ['全部', '小学', '初中'],
    // 记录当前选中的索引
    districtIndex: 0,
    townIndex: 0,
    typeIndex: 0,
    periodIndex: 0
  },

  /**
   * Lifecycle function--Called when page load
   */
  onLoad(options) {
    this.initData()
  },

  /**
   * 初始化数据
   */
  initData() {
    this.setData({ loading: true })

    // 并行加载区域、学校类型和学校数据
    Promise.all([
      this.loadDistricts(),
      this.loadSchoolTypes(),
      this.loadSchools()
    ]).then(() => {
      // 加载完区域后，加载当前区域的乡镇
      return this.loadTowns(this.data.selectedDistrict)
    }).then(() => {
      this.setData({ loading: false })
    }).catch(err => {
      console.error('初始化数据失败:', err)
      this.setData({ loading: false })
      wx.showToast({
        title: '加载数据失败',
        icon: 'error'
      })
    })
  },

  /**
   * 加载区域列表
   */
  loadDistricts() {
    return request({
      url: '/api/districts',
      method: 'GET'
    }).then(res => {
      if (res.code === 200 && res.data) {
        const districts = res.data
        // 找到嘉定区的索引
        const jiadingIndex = districts.indexOf('嘉定区')
        this.setData({
          districts: districts,
          districtIndex: jiadingIndex >= 0 ? jiadingIndex : 0,
          selectedDistrict: districts[jiadingIndex >= 0 ? jiadingIndex : 0] || '嘉定区'
        })
        return districts
      } else {
        throw new Error('加载区域失败')
      }
    })
  },

  /**
   * 加载乡镇列表
   */
  loadTowns(district) {
    return request({
      url: '/api/towns',
      method: 'GET',
      data: { district: district }
    }).then(res => {
      if (res.code === 200 && res.data) {
        const towns = ['全部', ...res.data]
        this.setData({
          towns: towns,
          townIndex: 0,
          selectedTown: '全部'
        })
        return towns
      } else {
        throw new Error('加载乡镇失败')
      }
    })
  },

  /**
   * 加载学校类型列表
   */
  loadSchoolTypes() {
    return request({
      url: '/api/school_types',
      method: 'GET'
    }).then(res => {
      if (res.code === 200 && res.data) {
        const types = ['全部', ...res.data]
        this.setData({
          types: types,
          typeIndex: 0,
          selectedType: '全部'
        })
        return types
      } else {
        throw new Error('加载学校类型失败')
      }
    })
  },

  /**
   * 加载学校列表
   */
  loadSchools() {
    this.setData({ loading: true })

    // 构建请求参数，不传district参数则后端默认返回嘉定区
    const params = {}
    if (this.data.selectedTown !== '全部') {
      params.town = this.data.selectedTown
    }
    if (this.data.selectedType !== '全部') {
      params.school_type = this.data.selectedType
    }

    return request({
      url: '/api/schools',
      method: 'GET',
      data: params
    }).then(res => {
      if (res.code === 200 && res.data) {
        this.setData({
          schools: res.data,
          filteredSchools: res.data,
          loading: false,
          // 更新当前筛选的区域
          selectedDistrict: res.filter?.district || '嘉定区'
        })
        return res.data
      } else {
        this.setData({ loading: false })
        throw new Error('加载数据失败')
      }
    }).catch(err => {
      console.error('加载学校列表失败:', err)
      this.setData({ loading: false })
      wx.showToast({
        title: '网络错误',
        icon: 'error'
      })
      throw err
    })
  },

  /**
   * 筛选学校 - 重新请求后端
   */
  filterSchools() {
    this.setData({ loading: true })

    // 构建请求参数
    const params = {}
    if (this.data.selectedDistrict !== '全部') {
      params.district = this.data.selectedDistrict
    }
    if (this.data.selectedTown !== '全部') {
      params.town = this.data.selectedTown
    }
    if (this.data.selectedType !== '全部') {
      params.school_type = this.data.selectedType
    }
    if (this.data.selectedPeriod !== '全部') {
      params.school_period = this.data.selectedPeriod
    }

    request({
      url: '/api/schools',
      method: 'GET',
      data: params
    }).then(res => {
      if (res.code === 200 && res.data) {
        this.setData({
          schools: res.data,
          filteredSchools: res.data,
          loading: false
        })
      } else {
        this.setData({ loading: false })
        wx.showToast({
          title: '加载数据失败',
          icon: 'error'
        })
      }
    }).catch(err => {
      console.error('筛选学校失败:', err)
      this.setData({ loading: false })
      wx.showToast({
        title: '网络错误',
        icon: 'error'
      })
    })
  },

  /**
   * 区域筛选
   */
  onDistrictChange(e) {
    const index = e.detail.value
    const district = this.data.districts[index]
    
    this.setData({
      districtIndex: index,
      selectedDistrict: district,
      selectedTown: '全部',
      townIndex: 0
    })

    // 加载新区域的乡镇列表，然后筛选学校
    this.loadTowns(district).then(() => {
      this.filterSchools()
    })
  },

  /**
   * 乡镇筛选
   */
  onTownChange(e) {
    const index = e.detail.value
    this.setData({
      townIndex: index,
      selectedTown: this.data.towns[index]
    }, () => {
      this.filterSchools()
    })
  },

  /**
   * 学校类型筛选
   */
  onTypeChange(e) {
    const index = e.detail.value
    this.setData({
      typeIndex: index,
      selectedType: this.data.types[index]
    }, () => {
      this.filterSchools()
    })
  },

  /**
   * 学段筛选
   */
  onPeriodChange(e) {
    const index = e.detail.value
    this.setData({
      periodIndex: index,
      selectedPeriod: this.data.periods[index]
    }, () => {
      this.filterSchools()
    })
  },

  /**
   * 点击学校卡片
   */
  onSchoolTap(e) {
    const school = e.currentTarget.dataset.school
    // 跳转到学校详情页
    wx.navigateTo({
      url: `/pages/school_detail/detail?schoolId=${school.school_id}`,
      fail: () => {
        wx.showToast({
          title: '详情页开发中',
          icon: 'none'
        })
      }
    })
  },

  /**
   * 清除筛选条件
   */
  clearFilter() {
    this.setData({
      districtIndex: 0,
      townIndex: 0,
      typeIndex: 0,
      periodIndex: 0,
      selectedDistrict: this.data.districts[0] || '嘉定区',
      selectedTown: '全部',
      selectedType: '全部',
      selectedPeriod: '全部'
    })
    // 重新加载乡镇列表和学校数据
    this.loadTowns(this.data.selectedDistrict).then(() => {
      this.filterSchools()
    })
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
    this.initData()
    wx.stopPullDownRefresh()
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