import { useEffect, useState } from 'react';
import { Alert, Card, Col, Row, Select, Statistic, Table, Typography } from 'antd';
import api from '../api/apiService';
import { errorText } from '../utils/errors';
interface RowData {category_id:number;category:string;supply:number;demand:number;completed_count:number;average_price:number|null}
export default function StatisticsPage(){
  const [rows,setRows]=useState<RowData[]>([]);const [campuses,setCampuses]=useState<{id:number;name:string}[]>([]);const [campus,setCampus]=useState<number>();const [loading,setLoading]=useState(true);const [error,setError]=useState('');
  useEffect(()=>{api.get('/api/campuses').then(r=>setCampuses(r.data)).catch(e=>setError(errorText(e)))},[]);
  useEffect(()=>{let active=true;setLoading(true);setError('');api.get('/api/statistics/supply-demand',{params:{campus_id:campus}}).then(r=>{if(active)setRows(r.data)}).catch(e=>{if(active)setError(errorText(e))}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[campus]);
  return <div><Typography.Title level={2}>校园供需概览</Typography.Title>
    <Typography.Paragraph type="secondary">数据来自当前数据库。供应为可交易的出售与赠送帖，需求为有效求购帖；锁定与下架帖子不计入。成交指标只统计双方已确认订单，均价含免费赠送。</Typography.Paragraph>
    <Select aria-label="统计校区" placeholder="全部校区" allowClear style={{width:200,marginBottom:24}} onChange={setCampus} options={campuses.map(c=>({value:c.id,label:c.name}))}/>
    {error?<Alert type="error" message={error}/>:<><Row gutter={[16,16]} style={{marginBottom:24}}>{[['在售 / 赠送',rows.reduce((a,r)=>a+r.supply,0)],['有效求购',rows.reduce((a,r)=>a+r.demand,0)],['累计成交',rows.reduce((a,r)=>a+r.completed_count,0)]].map(([label,value])=><Col xs={24} md={8} key={label}><Card><Statistic loading={loading} title={label} value={value}/></Card></Col>)}</Row>
    <Table<RowData> rowKey="category_id" dataSource={rows} loading={loading} pagination={false} scroll={{x:650}} columns={[{title:'类别',dataIndex:'category'},{title:'供应（条）',dataIndex:'supply'},{title:'求购（条）',dataIndex:'demand'},{title:'供需差（供应−求购）',render:(_,r)=>r.supply-r.demand},{title:'已完成订单（笔）',dataIndex:'completed_count'},{title:'成交均价（元）',dataIndex:'average_price',render:(v:number|null)=>v===null?'—':v.toFixed(2)}]}/></>}
  </div>;
}
