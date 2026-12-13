import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Alert, App, Button, Card, Empty, Segmented, Space, Spin, Tag, Typography } from 'antd';
import { useAuth } from '../hooks/useAuth';
import service from '../api/transactionService';
import type { Transaction } from '../types/transaction.types';
import { errorText } from '../utils/errors';

export default function TransactionsPage(){
  const {user,isLoading}=useAuth();const navigate=useNavigate();const {message,modal}=App.useApp();
  const [orders,setOrders]=useState<Transaction[]>([]);const [loading,setLoading]=useState(true);const [busy,setBusy]=useState<number|null>(null);
  const [error,setError]=useState('');const [filter,setFilter]=useState('all');const [page,setPage]=useState(0);
  async function load(){setLoading(true);setError('');try{setOrders(await service.getMyTransactions(page*20));}catch(e){setError(errorText(e))}finally{setLoading(false)}}
  useEffect(()=>{if(!isLoading&&!user)navigate('/login');if(user)void load()},[user,isLoading,page]);
  async function act(order:Transaction,action:'confirm'|'cancel'){
    setBusy(order.id);try{if(action==='confirm')await service.confirmTransaction(order.id);else await service.cancelTransaction(order.id);message.success(action==='confirm'?'确认已记录':'订单已取消，商品重新上架');await load()}
    catch(e){message.error(errorText(e))}finally{setBusy(null)}
  }
  const visible=orders.filter(o=>filter==='all'||o.status===filter);
  return <div style={{maxWidth:1000,margin:'0 auto'}}>
    <Typography.Title level={2}>我的交易</Typography.Title>
    <Alert type="info" showIcon message="线下交付后再确认；双方确认后成交。未有人确认时，任意一方均可取消。平台不处理真实支付。" style={{marginBottom:20}}/>
    <Space wrap style={{marginBottom:20}}><Segmented value={filter} onChange={v=>setFilter(String(v))} options={[{label:'全部',value:'all'},{label:'待成交',value:'pending'},{label:'已完成',value:'completed'},{label:'已取消',value:'cancelled'}]}/><Button onClick={load}>刷新</Button></Space>
    {error?<Alert type="error" message={error}/>:loading?<Spin/>:visible.length===0?<Empty description="本页暂无对应交易"/>:visible.map(o=>{
      const isBuyer=user?.id===o.buyer_id;const confirmed=isBuyer?o.buyer_confirmed:o.seller_confirmed;
      return <Card key={o.id} style={{marginBottom:16}} title={<Link to={`/posts/${o.post_id}`}>{o.product_title}</Link>} extra={<Tag color={o.status==='completed'?'green':o.status==='pending'?'blue':'default'}>{{pending:'待成交',completed:'已完成',cancelled:'已取消'}[o.status]}</Tag>}>
        <Space wrap><span>订单 #{o.id}</span><span>{isBuyer?'我购买的':'我卖出的'}</span><strong>成交约定价 ¥{o.agreed_price}</strong><span>对方：{isBuyer?o.seller.username:o.buyer.username}</span></Space>
        <p>买家确认：{o.buyer_confirmed?'已确认':'未确认'} · 卖家确认：{o.seller_confirmed?'已确认':'未确认'}</p>
        {o.status==='pending'&&<Space wrap><Button type="primary" disabled={confirmed} loading={busy===o.id} onClick={()=>modal.confirm({title:'确认已完成线下交付？',content:'确认后不能直接取消订单。双方确认后商品变为已售出。',okText:'确认交付完成',cancelText:'返回',onOk:()=>act(o,'confirm')})}>{confirmed?'您已确认':'确认交付完成'}</Button>
          <Button danger disabled={o.buyer_confirmed||o.seller_confirmed} loading={busy===o.id} onClick={()=>modal.confirm({title:'取消订单并释放商品？',okText:'取消订单',cancelText:'返回',onOk:()=>act(o,'cancel')})}>取消订单</Button>
          <Button onClick={()=>navigate(`/chat/${o.post_id}/${isBuyer?o.seller_id:o.buyer_id}`)}>联系对方</Button></Space>}
      </Card>;
    })}
    <Space style={{marginTop:16}}><Button disabled={page===0||loading} onClick={()=>setPage(page-1)}>上一页</Button><span>第 {page+1} 页（每页20条，筛选作用于本页）</span><Button disabled={orders.length<20||loading} onClick={()=>setPage(page+1)}>下一页</Button></Space>
  </div>;
}
