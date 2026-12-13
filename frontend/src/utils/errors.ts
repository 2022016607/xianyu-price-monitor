import axios from 'axios';
export function errorText(error: unknown): string {
  if(axios.isAxiosError(error)) {
    const detail=error.response?.data?.detail;
    if(typeof detail==='string') return detail;
    if(Array.isArray(detail)) return detail.map(d=>`${d.loc?.slice(1).join('.')||'输入'}: ${d.msg}`).join('；');
  }
  return '操作失败，请检查网络后重试';
}
