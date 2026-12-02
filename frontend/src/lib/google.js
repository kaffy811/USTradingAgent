// The official GIS button owns Google consent; this app only sends its ID token
// to the same-origin backend. No token logging or automatic One Tap prompt.
let loading
export function loadGoogleIdentity() {
  if (window.google?.accounts?.id) return Promise.resolve(window.google.accounts.id)
  if (loading) return loading
  loading = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true
    const timer = setTimeout(fail, 10000)
    function fail() {
      clearTimeout(timer); script.remove(); loading = undefined
      reject(new Error('Google 登录暂不可用，请使用邮箱验证码。'))
    }
    script.onerror = fail
    script.onload = () => {
      clearTimeout(timer)
      if (window.google?.accounts?.id) resolve(window.google.accounts.id)
      else fail()
    }
    document.head.appendChild(script)
  })
  return loading
}
