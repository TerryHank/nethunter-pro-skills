// SPDX-License-Identifier: GPL-2.0-only
/* Equuleus fixed-mode front cameras, 5.12 V4L2 API. No illuminator access. */
#include <linux/clk.h>
#include <linux/module.h>
#include <linux/firmware.h>
#include <linux/i2c.h>
#include <linux/of_device.h>
#include <linux/gpio/consumer.h>
#include <linux/regulator/consumer.h>
#include <linux/delay.h>
#include <linux/pm_runtime.h>
#include <asm/unaligned.h>
#include <media/v4l2-ctrls.h>
#include <media/v4l2-fwnode.h>
#include <media/v4l2-device.h>

struct eq_mode {
    const char *name, *fw;
    unsigned int width, height, hts, vts, code, id, idreg, bytes, freq, pixel;
};
static const struct eq_mode color = {
    "s5k3t1", "equuleus/s5k3t1.eqs",2592,1940,13104,2040,
    MEDIA_BUS_FMT_SGRBG10_1X10,0x3141,0,2,382500000,306000000
};
static const struct eq_mode mono = {
    "ov9282", "equuleus/ov9282.eqs",1280,800,1476,3612,
    MEDIA_BUS_FMT_Y10_1X10,0x9281,0x300a,1,382000000,152800000
};
struct eqcam {
    struct v4l2_subdev sd;
    struct media_pad pad;
    struct v4l2_ctrl_handler ctrls;
    struct clk *clk;
    struct gpio_desc *rst;
    struct regulator_bulk_data supply[3];
    struct mutex mutex;
    const struct eq_mode *m;
    s64 freq;
    bool streaming;
};
static inline struct eqcam *eq(struct v4l2_subdev *sd)
{
    return container_of(sd,struct eqcam,sd);
}
static int eq_write(struct eqcam *s,u16 reg,u16 val)
{
    struct i2c_client *c=v4l2_get_subdevdata(&s->sd);
    int n=s->m->bytes+2,ret;
    u8 buf[4]={reg>>8,reg&255,0,0};
    if(n==4)put_unaligned_be16(val,buf+2);
    else buf[2]=val;
    ret=i2c_master_send(c,buf,n);
    return ret==n?0:(ret<0?ret:-EIO);
}
static int eq_power(struct eqcam *s,bool on)
{
    int ret;
    if(!on){
        gpiod_set_value_cansleep(s->rst,1);
        usleep_range(1000,1200);
        clk_disable_unprepare(s->clk);
        return regulator_bulk_disable(3,s->supply);
    }
    ret=clk_prepare_enable(s->clk);
    if(ret)return ret;
    ret=regulator_bulk_enable(3,s->supply);
    if(ret){clk_disable_unprepare(s->clk);return ret;}
    usleep_range(11000,13000);
    gpiod_set_value_cansleep(s->rst,0);
    usleep_range(20000,21500);
    return 0;
}
static int eq_id(struct eqcam *s)
{
    struct i2c_client *c=v4l2_get_subdevdata(&s->sd);
    u8 addr[2],v[2];
    struct i2c_msg msg[]={{.addr=c->addr,.len=2,.buf=addr},
                          {.addr=c->addr,.len=2,.buf=v,.flags=I2C_M_RD}};
    int ret;
    put_unaligned_be16(s->m->idreg,addr);
    ret=i2c_transfer(c->adapter,msg,2);
    if(ret!=2)return ret<0?ret:-EIO;
    if(get_unaligned_be16(v)!=s->m->id)return -ENODEV;
    dev_info(&c->dev,"%s id %04x verified\n",s->m->name,s->m->id);
    return 0;
}
static int eq_table(struct eqcam *s)
{
    const struct firmware *fw;
    const u8 *p;
    int ret,i;
    struct i2c_client *c=v4l2_get_subdevdata(&s->sd);
    ret=request_firmware(&fw,s->m->fw,&c->dev);
    if(ret)return ret;
    p=fw->data;
    if(fw->size<8 || memcmp(p,"EQS1",4) || get_unaligned_be16(p+4)!=s->m->id ||
        fw->size!=8+6*get_unaligned_be16(p+6)){ret=-EINVAL;goto out;}
    for(i=8;i<fw->size;i+=6){
        u16 addr=get_unaligned_be16(p+i),val=get_unaligned_be16(p+i+2);
        u16 us=get_unaligned_be16(p+i+4);
        if(addr==0x100 || us>10000){ret=-EINVAL;goto out;}
        ret=eq_write(s,addr,val);
        if(ret){dev_err(&c->dev,"sequence failed at %d: %d\n",i,ret);break;}
        if(addr==0x103 && s->m==&mono)us=5000;
        if(us)usleep_range(us,us+500);
    }
out:
    release_firmware(fw);
    return ret;
}
static int eq_ctrl(struct v4l2_ctrl *ctrl)
{
    struct eqcam *s=container_of(ctrl->handler,struct eqcam,ctrls);
    u32 v=ctrl->val;
    int ret;
    if(!s->streaming)return 0;
    if(ctrl->id==V4L2_CID_ANALOGUE_GAIN)
        return eq_write(s,s->m==&mono?0x3509:0x204,v);
    if(ctrl->id!=V4L2_CID_EXPOSURE)return 0;
    if(s->m==&color)return eq_write(s,0x202,v);
    ret=eq_write(s,0x3500,v>>12);
    if(!ret)ret=eq_write(s,0x3501,(v>>4)&255);
    if(!ret)ret=eq_write(s,0x3502,(v<<4)&255);
    return ret;
}
static const struct v4l2_ctrl_ops ctrl_ops={.s_ctrl=eq_ctrl};
static int eq_stream(struct v4l2_subdev *sd,int enable)
{
    struct eqcam *s=eq(sd);
    int ret=0;
    mutex_lock(&s->mutex);
    if (!!enable==s->streaming)goto done;
    if(enable){
        ret=eq_power(s,true);
        if(ret)goto done;
        ret=eq_table(s);
        if(ret)goto off;
        s->streaming=true;
        ret=__v4l2_ctrl_handler_setup(&s->ctrls);
        if(!ret)ret=eq_write(s,0x100,s->m==&mono?1:0x100);
        if(!ret)goto done;
    } else {
        ret=eq_write(s,0x100,0);
        msleep(35);
    }
off:
    s->streaming=false;
    eq_power(s,false);
done:
    mutex_unlock(&s->mutex);
    return ret;
}
static int eq_fmt(struct v4l2_subdev *sd,struct v4l2_subdev_pad_config *cfg,
                   struct v4l2_subdev_format *fmt)
{
    const struct eq_mode *m=eq(sd)->m;
    if(fmt->pad)return -EINVAL;
    fmt->format=(struct v4l2_mbus_framefmt){.width=m->width,.height=m->height,
        .code=m->code,.field=V4L2_FIELD_NONE,.colorspace=V4L2_COLORSPACE_RAW};
    return 0;
}
static int eq_code(struct v4l2_subdev *sd,struct v4l2_subdev_pad_config *cfg,
                   struct v4l2_subdev_mbus_code_enum *e)
{
    if(e->index||e->pad)return -EINVAL;
    e->code=eq(sd)->m->code;
    return 0;
}
static int eq_size(struct v4l2_subdev *sd,struct v4l2_subdev_pad_config *cfg,
                   struct v4l2_subdev_frame_size_enum *e)
{
    const struct eq_mode *m=eq(sd)->m;
    if(e->index||e->pad||e->code!=m->code)return -EINVAL;
    e->min_width=e->max_width=m->width;
    e->min_height=e->max_height=m->height;
    return 0;
}
static int eq_sel(struct v4l2_subdev *sd,struct v4l2_subdev_pad_config *cfg,
                  struct v4l2_subdev_selection *e)
{
    if(e->pad)return -EINVAL;
    switch(e->target){
    case V4L2_SEL_TGT_NATIVE_SIZE:
    case V4L2_SEL_TGT_CROP_BOUNDS:
    case V4L2_SEL_TGT_CROP_DEFAULT:
    case V4L2_SEL_TGT_CROP:
        e->r=(struct v4l2_rect){0,0,eq(sd)->m->width,eq(sd)->m->height};
        return 0;
    default:return -EINVAL;
    }
}
static const struct v4l2_subdev_video_ops video_ops={.s_stream=eq_stream};
static const struct v4l2_subdev_pad_ops pad_ops={
    .get_fmt=eq_fmt,.set_fmt=eq_fmt,.enum_mbus_code=eq_code,.enum_frame_size=eq_size,.get_selection=eq_sel};
static const struct v4l2_subdev_ops ops={.video=&video_ops,.pad=&pad_ops};
static int eq_probe(struct i2c_client *c)
{
    struct eqcam *s;
    struct device *dev=&c->dev;
    struct v4l2_ctrl_handler *h;
    struct v4l2_ctrl *ctrl;
    struct v4l2_fwnode_device_properties props;
    int ret;
    s=devm_kzalloc(dev,sizeof(*s),GFP_KERNEL);
    if(!s)return -ENOMEM;
    s->m=of_device_get_match_data(dev);
    if(!s->m)return -EINVAL;
    mutex_init(&s->mutex);
    v4l2_i2c_subdev_init(&s->sd,c,&ops);
    snprintf(s->sd.name,sizeof(s->sd.name),"%s %d-%04x",s->m->name,i2c_adapter_id(c->adapter),c->addr);
    s->supply[0].supply="vif";s->supply[1].supply="vana";s->supply[2].supply="vdig";
    ret=devm_regulator_bulk_get(dev,3,s->supply);
    if(ret)return dev_err_probe(dev,ret,"camera regulators\n");
    s->clk=devm_clk_get(dev,NULL);
    if(IS_ERR(s->clk))return PTR_ERR(s->clk);
    ret=clk_set_rate(s->clk,24000000);
    if(ret)return ret;
    s->rst=devm_gpiod_get(dev,"reset",GPIOD_OUT_HIGH);
    if(IS_ERR(s->rst))return PTR_ERR(s->rst);
    ret=eq_power(s,true);
    if(ret)return ret;
    ret=eq_id(s);
    eq_power(s,false);
    if(ret)return dev_err_probe(dev,ret,"camera ID read failed\n");
    h=&s->ctrls;
    v4l2_ctrl_handler_init(h,10);h->lock=&s->mutex;
    s->sd.ctrl_handler=h;
    s->freq=s->m->freq;
    ctrl=v4l2_ctrl_new_int_menu(h,NULL,V4L2_CID_LINK_FREQ,0,0,&s->freq);
    if(ctrl)ctrl->flags|=V4L2_CTRL_FLAG_READ_ONLY;
    v4l2_ctrl_new_std(h,NULL,V4L2_CID_PIXEL_RATE,s->m->pixel,s->m->pixel,1,s->m->pixel);
    ret=s->m->hts-s->m->width;
    ctrl=v4l2_ctrl_new_std(h,NULL,V4L2_CID_HBLANK,ret,ret,1,ret);
    if(ctrl)ctrl->flags|=V4L2_CTRL_FLAG_READ_ONLY;
    ret=s->m->vts-s->m->height;
    ctrl=v4l2_ctrl_new_std(h,NULL,V4L2_CID_VBLANK,ret,ret,1,ret);
    if(ctrl)ctrl->flags|=V4L2_CTRL_FLAG_READ_ONLY;
    v4l2_ctrl_new_std(h,&ctrl_ops,V4L2_CID_EXPOSURE,4,s->m->vts-20,1,s->m==&mono?274:512);
    v4l2_ctrl_new_std(h,&ctrl_ops,V4L2_CID_ANALOGUE_GAIN,s->m==&mono?16:32,
        s->m==&mono?255:512,1,s->m==&mono?40:32);
    ret=v4l2_fwnode_device_parse(dev,&props);
    if(ret)goto fail;
    ret=v4l2_ctrl_new_fwnode_properties(h,&ctrl_ops,&props);
    if(!ret)ret=h->error;
    if(ret)goto fail;
    s->sd.entity.function=MEDIA_ENT_F_CAM_SENSOR;
    s->sd.flags|=V4L2_SUBDEV_FL_HAS_DEVNODE;
    s->pad.flags=MEDIA_PAD_FL_SOURCE;
    ret=media_entity_pads_init(&s->sd.entity,1,&s->pad);
    if(ret)goto fail;
    ret=v4l2_async_register_subdev_sensor_common(&s->sd);
    if(!ret)return 0;
    media_entity_cleanup(&s->sd.entity);
fail:
    v4l2_ctrl_handler_free(h);
    return ret;
}
static int eq_remove(struct i2c_client *c)
{
    struct v4l2_subdev *sd=i2c_get_clientdata(c);
    v4l2_async_unregister_subdev(sd);
    eq_stream(sd,0);
    media_entity_cleanup(&sd->entity);
    v4l2_ctrl_handler_free(sd->ctrl_handler);
    return 0;
}
static const struct of_device_id match[]={
    {.compatible="samsung,s5k3t1",.data=&color},
    {.compatible="ovti,ov9282",.data=&mono},
    {}
};
MODULE_DEVICE_TABLE(of,match);
static struct i2c_driver equuleus_cam_driver={
    .driver={.name="equuleus-cameras",.of_match_table=match},
    .probe_new=eq_probe,.remove=eq_remove
};
module_i2c_driver(equuleus_cam_driver);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Xiaomi Mi 8 Pro front and infrared sensor interfaces");
