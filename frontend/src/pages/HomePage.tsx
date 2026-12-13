import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert, Button, Empty, Input, InputNumber, Pagination, Segmented, Select, Space, Spin, Typography } from 'antd';
import api from '../api/apiService';
import service from '../api/postService';
import PostCard from '../components/PostCard';
import type { Post, PostType, Category } from '../types/post.types';
import { errorText } from '../utils/errors';
import './HomePage.css';

export default function HomePage(){
  const [posts,setPosts]=useState<Post[]>([]);const [total,setTotal]=useState(0);const [loading,setLoading]=useState(true);const [error,setError]=useState('');
  const [categories,setCategories]=useState<Category[]>([]);const [campuses,setCampuses]=useState<Category[]>([]);
  const [kind,setKind]=useState('all');const [keyword,setKeyword]=useState('');const [category,setCategory]=useState<number>();
  const [campus,setCampus]=useState<number>();const [minimum,setMinimum]=useState<number|null>(null);const [maximum,setMaximum]=useState<number|null>(null);
  const [sort,setSort]=useState<'latest'|'price_asc'|'price_desc'>('latest');const [page,setPage]=useState(1);const [refresh,setRefresh]=useState(0);
  useEffect(()=>{Promise.all([service.getCategories(),api.get('/api/campuses')]).then(([c,r])=>{setCategories(c);setCampuses(r.data)}).catch(e=>setError(errorText(e)))},[]);
  useEffect(()=>{let active=true;setLoading(true);setError('');
    service.getPosts({post_type:kind==='all'?undefined:kind as PostType,keyword:keyword||undefined,category_id:category,campus_id:campus,min_price:minimum??undefined,max_price:maximum??undefined,sort_by:sort,skip:(page-1)*12,limit:12})
    .then(r=>{if(active){setPosts(r.posts);setTotal(r.total)}}).catch(e=>{if(active)setError(errorText(e))}).finally(()=>{if(active)setLoading(false)});
    return()=>{active=false};
  },[kind,keyword,category,campus,minimum,maximum,sort,page,refresh]);
  return <div>
    <section className="market-hero"><div><span className="market-eyebrow">CAMPUS MARKET / 校园循环</span><Typography.Title level={1}>让闲置，遇见需要。</Typography.Title><p>同校区交易 · 明确预算匹配 · 双方确认成交</p></div><Link to="/posts/new"><Button type="primary" size="large">发布商品 / 求购</Button></Link></section>
    <div className="market-filters">
      <Segmented value={kind} options={[{value:'all',label:'全部'},{value:'sell',label:'出售'},{value:'buy',label:'求购'},{value:'free',label:'免费赠送'}]} onChange={v=>{setKind(String(v));setPage(1)}}/>
      <Space wrap style={{marginTop:16}}>
        <Input.Search aria-label="商品关键词" placeholder="搜索商品或求购" allowClear style={{width:250}} onSearch={v=>{setKeyword(v);setPage(1)}}/>
        <Select aria-label="类别筛选" placeholder="全部类别" allowClear value={category} style={{width:140}} options={categories.map(c=>({value:c.id,label:c.name}))} onChange={v=>{setCategory(v);setPage(1)}}/>
        <Select aria-label="校区筛选" placeholder="全部校区" allowClear value={campus} style={{width:140}} options={campuses.map(c=>({value:c.id,label:c.name}))} onChange={v=>{setCampus(v);setPage(1)}}/>
        <InputNumber aria-label="最低价格" placeholder="最低价" min={0} value={minimum} onChange={v=>{setMinimum(v);setPage(1)}}/>
        <InputNumber aria-label="最高价格" placeholder="最高价" min={0} value={maximum} onChange={v=>{setMaximum(v);setPage(1)}}/>
        <Select aria-label="排序" value={sort} style={{width:130}} options={[{value:'latest',label:'最新发布'},{value:'price_asc',label:'价格升序'},{value:'price_desc',label:'价格降序'}]} onChange={v=>{setSort(v);setPage(1)}}/>
        <Button onClick={()=>setRefresh(refresh+1)}>刷新</Button>
      </Space>
    </div>
    <Typography.Paragraph type="secondary">当前可交易 / 有效求购共 {total} 条 · 求购帖价格筛选按预算上限计算</Typography.Paragraph>
    {error?<Alert type="error" message={error}/>:loading?<div style={{padding:60,textAlign:'center'}}><Spin/></div>:posts.length?<div className="market-grid">{posts.map(p=><PostCard key={p.id} post={p}/>)}</div>:<Empty description="没有符合条件的帖子，试试放宽筛选条件"/>}
    <Pagination current={page} total={total} pageSize={12} showSizeChanger={false} onChange={setPage} style={{margin:'28px 0',justifyContent:'center'}}/>
  </div>;
}
