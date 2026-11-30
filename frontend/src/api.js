export async function request(path,options={}) {
  const response=await fetch(path,options)
  let data;try {data=await response.json()}catch {throw new Error('服务响应异常，请稍后重试。')}
  if(!response.ok){const error=new Error(data.error?.message||data.detail?.message||data.detail||'请求失败。');error.status=response.status;error.code=data.error?.code||data.detail?.error_code;throw error}
  return data
}
const post=(path,body)=>request('/api/v1/auth'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
export const meApi=token=>request('/api/v1/auth/me',{headers:{Authorization:`Bearer ${token}`}})
export const refreshApi=refresh_token=>post('/refresh',{refresh_token})
export const verifyEmailCodeApi=(email,challenge_id,code)=>post('/email/verify',{email,challenge_id,code})
export const challengeEmail=email=>post('/email/challenge',{email})
export const authHeaders=token=>({'Content-Type':'application/json',Authorization:`Bearer ${token}`})
