Page({

  data: {
    keyword: "",
    
    // 筛选器数据
    districts: ["区域", "嘉定区"],
    districtIndex: 1, // 默认选中嘉定区
    
    // 区域详细数据（用于自定义选择器）
    allDistricts: [
      { name: "黄浦区", enabled: false },
      { name: "徐汇区", enabled: false },
      { name: "长宁区", enabled: false },
      { name: "静安区", enabled: false },
      { name: "普陀区", enabled: false },
      { name: "虹口区", enabled: false },
      { name: "杨浦区", enabled: false },
      { name: "闵行区", enabled: false },
      { name: "宝山区", enabled: false },
      { name: "嘉定区", enabled: true },
      { name: "浦东新区", enabled: false },
      { name: "金山区", enabled: false },
      { name: "松江区", enabled: false },
      { name: "青浦区", enabled: false },
      { name: "奉贤区", enabled: false },
      { name: "崇明区", enabled: false }
    ],
    showDistrictPicker: false,
    selectedDistrict: "嘉定区",
    
    schoolTypes: ["类型", "公办", "民办"],
    typeIndex: 0,
    
    sortOptions: ["排序", "距离最近", "评分最高", "最新发布"],
    sortIndex: 0,
    
    // 公告横幅
    showNoticeBar: true,
    
    // 首次使用弹窗
    showFirstUseModal: false,
    
    // 学校列表
    hasMore: false,
    loading: false,
    
    schoolList: [
      {
        id: 1,
        name: "嘉定区普通小学",
        cover: "/assets/school1.jpg",
        address: "嘉定镇街道",
        distance: "2.5km",
        type: "公办",
        rating: "4.8",
        tags: [
          { label: "公办小学", type: "green" },
          { label: "区重点", type: "blue" }
        ],
        catchmentAreas: "普通小区、嘉定花园"
      },
      {
        id: 2,
        name: "嘉定区实验小学",
        cover: "/assets/school2.jpg",
        address: "嘉定新城",
        distance: "3.1km",
        type: "公办",
        rating: "4.9",
        tags: [
          { label: "公办小学", type: "green" },
          { label: "市重点", type: "blue" }
        ],
        catchmentAreas: "实验小学学区房"
      },
      {
        id: 3,
        name: "嘉定区城中路小学",
        cover: "/assets/school3.jpg",
        address: "嘉定镇城中路",
        distance: "1.8km",
        type: "公办",
        rating: "4.6",
        tags: [
          { label: "公办小学", type: "green" },
          { label: "百年名校", type: "orange" }
        ],
        catchmentAreas: "城中小区、老城区"
      }
    ]
  },

  onLoad() {
    // 检查是否首次使用
    const hasShownModal = wx.getStorageSync('hasShownFirstUseModal')
    if (!hasShownModal) {
      this.setData({ showFirstUseModal: true })
    }
    
    // 检查是否关闭过公告栏
    const noticeClosed = wx.getStorageSync('noticeBarClosed')
    if (noticeClosed) {
      this.setData({ showNoticeBar: false })
    }
  },

  // 关闭公告横幅
  onCloseNoticeBar() {
    this.setData({ showNoticeBar: false })
    wx.setStorageSync('noticeBarClosed', true)
  },

  // 关闭首次使用弹窗
  onCloseFirstUseModal() {
    this.setData({ showFirstUseModal: false })
    wx.setStorageSync('hasShownFirstUseModal', true)
  },

  // 显示区域选择器
  showDistrictPicker() {
    this.setData({ showDistrictPicker: true })
  },

  // 隐藏区域选择器
  hideDistrictPicker() {
    this.setData({ showDistrictPicker: false })
  },

  // 选择区域
  onSelectDistrict(e) {
    const { name, enabled } = e.currentTarget.dataset
    if (!enabled) {
      wx.showToast({
        title: '该区域数据筹备中',
        icon: 'none',
        duration: 2000
      })
      return
    }
    this.setData({
      selectedDistrict: name,
      showDistrictPicker: false
    })
  },

  // 阻止冒泡
  preventBubble() {},

  // 区域选择（原生picker备用）
  onDistrictChange(e) {
    const index = e.detail.value
    if (index === 0) {
      // 选择了"区域"，不做处理
      return
    }
    this.setData({ districtIndex: index })
  },

  // 类型选择
  onTypeChange(e) {
    this.setData({ typeIndex: e.detail.value })
  },

  // 排序选择
  onSortChange(e) {
    this.setData({ sortIndex: e.detail.value })
  },

  onSearchInput(e) {
    this.setData({
      keyword: e.detail.value
    })
    this.filterSchool()
  },

  filterSchool() {
    const keyword = this.data.keyword
    if (!keyword) {
      return
    }
    const filtered = this.data.schoolList.filter(item => {
      return item.name.includes(keyword)
    })
    this.setData({ schoolList: filtered })
  },

  // 快捷入口点击
  onQuickEntry(e) {
    const type = e.currentTarget.dataset.type
    switch (type) {
      case 'enrollment':
        wx.navigateTo({ url: '/pages/ai/index?question=招生政策' })
        break
      case 'catchment':
        wx.navigateTo({ url: '/pages/ai/index?question=对口小区' })
        break
      case 'progression':
        wx.navigateTo({ url: '/pages/ai/index?question=升学路径' })
        break
      case 'ai':
        wx.navigateTo({ url: '/pages/ai/index' })
        break
    }
  },

  // 学校卡片点击
  onSchoolTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/school_detail/detail?id=${id}` })
  },

  // 加载更多
  loadMore() {
    // TODO: 实现加载更多逻辑
  }
})