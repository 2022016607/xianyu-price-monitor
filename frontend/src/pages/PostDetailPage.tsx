import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { App, Alert, Button, Card, Descriptions, Empty, Image, Pagination, Space, Spin, Tag, Typography } from 'antd';
import { useAuth } from '../hooks/useAuth';
import postService from '../api/postService';
import transactionService from '../api/transactionService';
import api, { API_BASE_URL } from '../api/apiService';
import type { Post } from '../types/post.types';
import PostCard from '../components/PostCard';
import { errorText } from '../utils/errors';

const states = {available:'可交易',reserved:'交易中 · 已锁定',sold:'已成交',hidden:'已下架'};
export default function PostDetailPage() {
  const {id}=useParams(); const navigate=useNavigate(); const {user}=useAuth(); const {message,modal}=App.useApp();
  const [post,setPost]=useState<Post|null>(null); const [loading,setLoading]=useState(true);
  const [error,setError]=useState(''); const [busy,setBusy]=useState(false); const [favorite,setFavorite]=useState(false);
  const [matches,setMatches]=useState<Post[]>([]); const [total,setTotal]=useState(0); const [page,setPage]=useState(1);
  const [matchError,setMatchError]=useState('');
  useEffect(()=>{ let active=true; setLoading(true); setError('');setMatches([]);setPage(1);
    postService.getPostById(Number(id)).then(p=>{if(active)setPost(p)}).catch(e=>{if(active)setError(errorText(e))}).finally(()=>{if(active)setLoading(false)});
    return ()=>{active=false};
  },[id]);
  useEffect(()=>{setFavorite(false); if(user)postService.checkIfFavorited(Number(id)).then(setFavorite).catch(()=>{});},[id,user]);
  useEffect(()=>{let active=true;setMatchError(''); if(post?.post_type==='buy' && post.status==='available'){
    api.get(`/api/wanted/${post.id}/matches`,{params:{skip:(page-1)*12,limit:12}}).then(r=>{if(active){setMatches(r.data.posts);setTotal(r.data.total)}}).catch(e=>{if(active)setMatchError(errorText(e))});
  } return ()=>{active=false};},[post,page]);
  if(loading)return <Spin />;
  if(error || !post)return <Alert type="error" showIcon message={error||'商品不存在'} action={<Link to="/">返回首页</Link>} />;
  const mine=user?.id===post.owner.id;
  async function buy(){
    if(!user){navigate('/login');return;}
    setBusy(true);
    try {await transactionService.createTransaction({post_id:post!.id});message.success('下单成功，商品已锁定。线下交付后双方确认。');navigate('/transactions');}
    catch(e){message.error(errorText(e));postService.getPostById(Number(id)).then(setPost).catch(()=>{});}
    finally{setBusy(false);}
  }
  async function toggleFavorite(){
    if(!user){navigate('/login');return;}setBusy(true);
    try{if(favorite)await postService.unfavoritePost(post!.id);else await postService.favoritePost(post!.id);setFavorite(!favorite);}
    catch(e){message.error(errorText(e));}finally{setBusy(false);}
  }
  return <div style={{maxWidth:1000,margin:'0 auto'}}>
    <Link to="/">← 返回市场</Link>
    <Card style={{marginTop:20}}>
      <Space wrap><Tag color={post.status==='available'?'green':'default'}>{states[post.status]}</Tag><Tag>{post.post_type==='buy'?'求购':post.post_type==='free'?'赠送':'出售'}</Tag><Tag>{post.campus.name}</Tag></Space>
      <Typography.Title level={2}>{post.title}</Typography.Title>
      <Typography.Title level={3} style={{color:'#176b60'}}>{post.post_type==='buy'?`预算 ¥${post.price_min??0} – ¥${post.price}`:`¥${post.price}`}</Typography.Title>
      {post.images.length>0?<Image.PreviewGroup><Space wrap>{post.images.map(i=><Image key={i.id} src={i.image_url.startsWith('http')?i.image_url:API_BASE_URL+i.image_url} width={220} height={180} style={{objectFit:'cover'}} />)}</Space></Image.PreviewGroup>:null}
      <Typography.Paragraph style={{whiteSpace:'pre-wrap',marginTop:20}}>{post.description}</Typography.Paragraph>
      <Descriptions column={2} items={[{key:'owner',label:'发布者',children:<Link to={`/users/${post.owner.id}`}>{post.owner.username}</Link>},{key:'category',label:'类别',children:post.category.name}]} />
      <Space wrap style={{marginTop:20}}>
        {!mine && post.post_type!=='buy' && <Button type="primary" disabled={post.status!=='available'} loading={busy} onClick={()=>modal.confirm({title:'确认下单',content:'下单后商品将被锁定。平台不处理付款；请线下核实商品并交付。',okText:'确认下单',cancelText:'取消',onOk:buy})}>立即下单</Button>}
        {!mine && <Button onClick={()=>user?navigate(`/chat/${post.id}/${post.owner.id}`):navigate('/login')}>联系发布者</Button>}
        <Button loading={busy} onClick={toggleFavorite}>{favorite?'取消收藏':'收藏'}</Button>
        {mine && (post.status==='available'||post.status==='hidden') && <Button onClick={()=>navigate(`/posts/${post.id}/edit`)}>编辑</Button>}
        {mine && post.status==='available' && <Button danger onClick={()=>modal.confirm({title:'下架该帖子？',content:'保留历史记录，可以在编辑页面重新上架。',onOk:async()=>{try{await postService.deletePost(post.id);setPost({...post,status:'hidden'});message.success('已下架')}catch(e){message.error(errorText(e))}}})}>下架</Button>}
        {mine && post.status==='reserved' && <Link to="/transactions">处理交易</Link>}
      </Space>
    </Card>
    {post.post_type==='buy' && post.status==='available' && <section style={{marginTop:28}}>
      <Typography.Title level={3}>符合求购条件的商品</Typography.Title>
      <Typography.Paragraph type="secondary">同类别、同校区、价格在预算范围内，排除本人商品和非在售商品。按价格从低到高排列；匹配不代表商品细节完全符合需求，请先沟通。</Typography.Paragraph>
      {matchError?<Alert type="error" message={matchError}/>:matches.length?<div className="market-grid">{matches.map(p=><PostCard key={p.id} post={p}/>)}</div>:<Empty description="暂无符合条件的商品，可调整求购预算或校区"/>}
      <Pagination current={page} total={total} pageSize={12} onChange={setPage} hideOnSinglePage style={{marginTop:16}}/>
    </section>}
  </div>;
}
