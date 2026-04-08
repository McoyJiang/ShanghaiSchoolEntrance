const marked = require('../../utils/marked')
const { request, streamRequest, arrayBufferToString, useCloudCall } = require('../../utils/request')

let messageId = 0

Page({

  data: {
    inputValue: "",
    messages: [],
    scrollToView: "",
    sessionId: null,  // 存储session_id
    userId: null,     // 存储用户ID（openid），用于持久化记忆
    currentHints: [],  // 当前显示的hints
    
    // 快捷问题（嘉定区小学相关）
    quickQuestions: [
      "嘉定区有哪些公办小学？",
      "嘉定区小学入学政策是什么？",
      "嘉定区学区房如何划分？",
      "嘉定区小学对口小区查询"
    ]
  },

  onLoad() {
    // 获取已登录用户的 userId（用于持久化记忆）
    this.getUserId()
    // 页面加载时尝试恢复历史会话或创建新会话
    this.initSession()
  },

  onUnload() {
    // 页面卸载时清除session_id（可选）
    this.setData({
      sessionId: null
    })
  },

  // 获取用户ID（从登录信息中获取）
  getUserId() {
    const userInfo = wx.getStorageSync('userInfo')
    if (userInfo && userInfo.openid) {
      this.setData({
        userId: userInfo.openid
      })
      console.log('已登录用户，userId:', userInfo.openid)
    } else {
      console.log('用户未登录，不使用持久化记忆')
    }
  },
  
  // 获取当前用户ID（直接从本地存储读取，避免异步问题）
  _getCurrentUserId() {
    const userInfo = wx.getStorageSync('userInfo')
    return userInfo && userInfo.openid ? userInfo.openid : null
  },

  // 初始化会话（恢复历史或创建新会话）
  initSession() {
    const that = this
    const currentUserId = that._getCurrentUserId()
    
    if (currentUserId) {
      // 已登录用户：尝试加载历史对话记录
      that.loadHistoryAndCreateSession(currentUserId)
    } else {
      // 未登录用户：直接创建新会话
      that.createNewSession()
    }
  },

  // 加载历史对话记录并创建新会话
  loadHistoryAndCreateSession(userId) {
    const that = this
    
    // 从后端获取用户的对话历史
    request({
      url: `/api/user/memory/${userId}/episodes?limit=20`,
      method: 'GET'
    }).then(res => {
      if (res && res.code === 0 && res.data && res.data.episodes && res.data.episodes.length > 0) {
        console.log('加载到历史对话记录:', res.data.episodes.length, '条')
        
        // 将历史对话记录转换为messages格式
        const historyMessages = []
        const episodes = res.data.episodes
        
        episodes.forEach(episode => {
          if (episode.role === 'user') {
            historyMessages.push({
              id: messageId++,
              role: 'user',
              content: episode.content,
              nodes: episode.content
            })
          } else if (episode.role === 'assistant') {
            const html = marked.parse(episode.content || '')
            historyMessages.push({
              id: messageId++,
              role: 'ai',
              content: episode.content || '',
              nodes: html,
              hints: []
            })
          }
        })
        
        // 设置历史消息到页面
        that.setData({
          messages: historyMessages
        })
        
        console.log('历史对话记录已恢复')
      } else {
        console.log('没有历史对话记录')
      }
      
      // 无论是否有历史记录，都创建新会话
      that.createNewSession()
    }).catch(err => {
      console.error('加载历史对话记录失败:', err)
      // 失败时也创建新会话
      that.createNewSession()
    })
  },

  // 创建新的session（支持userId关联）
  createNewSession() {
    const that = this
    
    // 直接从本地存储获取用户ID，避免 setData 异步问题
    const currentUserId = that._getCurrentUserId()
    
    // 准备请求数据
    const requestData = {}
    
    // 如果已登录，传递userId实现持久化记忆
    if (currentUserId) {
      requestData.user_id = currentUserId
    }
    
    request({
      url: '/api/session',
      method: 'POST',
      data: requestData
    }).then(res => {
      if (res && res.session_id) {
        that.setData({
          sessionId: res.session_id
        })
        
        if (that.data.userId) {
          console.log('Session创建成功（已关联用户）:', res.session_id, 'userId:', that.data.userId)
        } else {
          console.log('Session创建成功（匿名模式）:', res.session_id)
        }
        
        // 将session_id保存到本地存储
        wx.setStorageSync('chat_session_id', res.session_id)
      }
    }).catch(err => {
      console.error('创建Session失败:', err)
      wx.showToast({
        title: '连接失败，请重试',
        icon: 'error'
      })
    })
  },

  onInput(e) {
    this.setData({
      inputValue: e.detail.value
    })
  },

  sendMessage() {
    const content = this.data.inputValue.trim()
    if (!content) return

    // 检查是否有session_id
    if (!this.data.sessionId) {
      wx.showToast({
        title: '会话未建立，请重试',
        icon: 'error'
      })
      this.createNewSession()
      return
    }

    // 清空当前hints
    this.setData({
      currentHints: []
    })

    // 添加用户消息
    const userMsg = {
      id: messageId++,
      role: "user",
      content,
      nodes: content
    }

    // 添加空AI消息（用于流式填充）
    const aiMsg = {
      id: messageId++,
      role: "ai",
      content: "",
      nodes: "",
      hints: []  // 存储该消息对应的hints
    }

    const messages = [...this.data.messages, userMsg, aiMsg]

    this.setData({
      messages,
      inputValue: "",
      scrollToView: `msg-${aiMsg.id}`
    })

    // 开始流式请求（使用v2接口）
    this.streamRequestV2(content, aiMsg.id)
  },

  // 点击hint快速发送
  onHintTap(e) {
    const hint = e.currentTarget.dataset.hint
    if (hint) {
      this.setData({
        inputValue: hint
      })
      // 自动发送
      this.sendMessage()
    }
  },

  // 点击快捷问题
  onQuickQuestion(e) {
    const question = e.currentTarget.dataset.question
    if (question) {
      this.setData({
        inputValue: question
      })
      // 自动发送
      this.sendMessage()
    }
  },

  // 分享对话
  onShareChat() {
    const { messages } = this.data
    if (messages.length === 0) {
      wx.showToast({
        title: '暂无对话内容',
        icon: 'none'
      })
      return
    }
    
    // 获取最后一条AI回复作为分享摘要
    let lastAIContent = ''
    let lastUserQuestion = ''
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'ai' && !lastAIContent) {
        lastAIContent = messages[i].content
      }
      if (messages[i].role === 'user' && !lastUserQuestion) {
        lastUserQuestion = messages[i].content
      }
      if (lastAIContent && lastUserQuestion) break
    }
    
    // 截取前50个字符作为摘要
    const summary = lastAIContent ? lastAIContent.substring(0, 50) + '...' : 'AI入学助手对话'
    const question = lastUserQuestion ? `关于"${lastUserQuestion.substring(0, 20)}..."的咨询` : ''
    
    // 复制对话内容到剪贴板
    let shareText = `🎓 嘉定区入学助手 - AI对话记录\n\n`
    shareText += `❓ 问题：${lastUserQuestion}\n\n`
    shareText += `🤖 回答：${lastAIContent}\n\n`
    shareText += `📱 扫码使用小程序体验更多功能`
    
    wx.setClipboardData({
      data: shareText,
      success: () => {
        wx.showToast({
          title: '对话已复制',
          icon: 'success'
        })
      }
    })
  },

  // 分享给朋友
  onShareAppMessage() {
    return {
      title: '嘉定区入学助手 - 智能咨询',
      path: '/pages/ai/index',
      imageUrl: ''
    }
  },

  // 分享到朋友圈
  onShareTimeline() {
    return {
      title: '嘉定区入学助手 - AI智能择校咨询',
      query: '',
      imageUrl: ''
    }
  },

  // 使用SSE格式的v2接口（支持userId持久化记忆）
  streamRequestV2(question, aiMsgId) {
    // 直接从本地存储获取用户ID，避免 setData 异步问题
    const currentUserId = this._getCurrentUserId()
    
    // 准备请求数据
    const requestData = {
      session_id: this.data.sessionId,
      query: question
    }
    
    // 如果已登录，传递userId实现持久化记忆同步
    if (currentUserId) {
      requestData.user_id = currentUserId
    }
    
    // 缓冲区用于处理不完整的SSE数据
    let buffer = ""

    const that = this

    const requestTask = streamRequest({
      url: '/api/query_stream',
      method: 'POST',
      data: requestData,
      onChunk: (data) => {
        const chunkStr = arrayBufferToString(data)
        buffer += chunkStr

        // 按SSE格式解析数据
        const messages = that.parseSSEMessages(buffer)
        
        // 更新缓冲区（保留未完成的部分）
        buffer = messages.remaining

        // 处理解析出的消息
        that.processSSEMessages(messages.parsed, aiMsgId)
      },
      onSuccess: () => {
        console.log("请求完成")
      },
      onFail: (err) => {
        console.error("请求失败", err)
        wx.showToast({
          title: '请求失败，请重试',
          icon: 'error'
        })
      }
    })
  },

  // 解析SSE消息
  parseSSEMessages(buffer) {
    const parsed = []
    const lines = buffer.split('\n')
    const remaining = lines.pop() || ""  // 最后一个可能不完整的行

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const jsonStr = line.substring(6).trim()
          if (jsonStr) {
            const data = JSON.parse(jsonStr)
            parsed.push(data)
          }
        } catch (e) {
          console.warn('解析SSE数据失败:', line, e)
        }
      }
    }

    return { parsed, remaining }
  },

  // 处理SSE消息
  processSSEMessages(messages, aiMsgId) {
    if (!messages.length) return

    let currentMessages = this.data.messages
    const index = currentMessages.findIndex(m => m.id === aiMsgId)
    if (index === -1) return

    for (const msg of messages) {
      const { type, data } = msg

      switch (type) {
        case 'status':
          // 状态更新，可以显示loading状态
          console.log('状态:', data)
          break

        case 'content':
          // 内容片段
          currentMessages[index].content += data
          // 转成 HTML
          const html = marked.parse(currentMessages[index].content)
          currentMessages[index].nodes = html
          break

        case 'hints':
          // 推荐问题
          if (Array.isArray(data) && data.length > 0) {
            currentMessages[index].hints = data
            this.setData({
              currentHints: data
            })
          }
          break

        case 'done':
          // 完成
          console.log('回答完成')
          break
      }
    }

    this.setData({
      messages: currentMessages,
      scrollToView: `msg-${aiMsgId}`
    })
  },

  // 旧版流式请求（保留兼容，支持userId持久化记忆）
  streamRequest(question, aiMsgId) {
    // 直接从本地存储获取用户ID，避免 setData 异步问题
    const currentUserId = this._getCurrentUserId()
    
    // 准备请求数据
    const requestData = {
      session_id: this.data.sessionId,
      query: question
    }
    
    // 如果已登录，传递userId实现持久化记忆同步
    if (currentUserId) {
      requestData.user_id = currentUserId
    }
    
    const that = this

    const requestTask = streamRequest({
      url: '/api/query_stream',
      method: 'POST',
      data: requestData,
      onChunk: (data) => {
        const chunkStr = arrayBufferToString(data)

        let messages = that.data.messages
        const index = messages.findIndex(m => m.id === aiMsgId)

        if (index !== -1) {
          messages[index].content += chunkStr
          // 转成 HTML
          const html = marked.parse(messages[index].content)
          // 转成 rich-text 节点
          messages[index].nodes = html

          that.setData({
            messages,
            scrollToView: `msg-${aiMsgId}`
          })
        }
      },
      onSuccess: () => {},
      onFail: (err) => {
        console.error("请求失败", err)
        wx.showToast({
          title: '请求失败，请重试',
          icon: 'error'
        })
      }
    })
  }

})